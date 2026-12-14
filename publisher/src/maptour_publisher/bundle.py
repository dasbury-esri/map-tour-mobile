"""Trip bundle, version 1: write and read (docs/trip-bundle-v1.md).

A bundle is a folder, or a ZIP named *.trip.zip, holding manifest.json,
trip.geojson, photos/ and track.gpx. The JSON Schemas are in
schema/trip-bundle/; the tests validate written bundles against them with an
independent validator (ajv) when Node is available.
"""

from __future__ import annotations

import atexit
import json
import re
import shutil
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from xml.sax.saxutils import escape

from . import __version__
from .mapimage import MapImage, MapImageError, check as check_map_image, image_size
from .trip import Place, TrackLine, Trip, _inside, _parse_time

FORMAT = "trip-bundle"
VERSION = 1
# Fixed namespace so ids derived from the same trip data are the same on every export.
_NS = uuid.UUID("6f0e8b52-3f7d-4c1e-9a55-1d2b0c7e4a10")


class BundleError(ValueError):
    pass


@dataclass
class Bundle:
    manifest: dict
    trip: Trip
    root: Path
    warnings: list[str]
    map_pdf: Path | None = None  # the field map's PDF, as imported in the app (manifest map.pdf)
    map_image: MapImage | None = None  # the field map as a JPEG/PNG with its corners (manifest map.image)


def _iso(t: datetime | None) -> str | None:
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if t else None


def _place_id(pl: Place) -> str:
    return pl.id or str(uuid.uuid5(_NS, f"place|{pl.lat:.7f}|{pl.lon:.7f}|{_iso(pl.time)}|{pl.title}"))


def _line_id(ln: TrackLine) -> str:
    first = ln.segments[0][0] if ln.segments and ln.segments[0] else (0, 0)
    t0 = next((t for seg in ln.times for t in seg if t), None)
    return ln.id or str(uuid.uuid5(_NS, f"line|{first[0]:.7f}|{first[1]:.7f}|{_iso(t0)}|{ln.name}"))


def is_bundle(path: Path) -> bool:
    path = Path(path)
    if path.is_dir():
        return (path / "manifest.json").is_file()
    return path.name.lower().endswith(".zip") and zipfile.is_zipfile(path)


# --- writing -----------------------------------------------------------------------

def write_bundle(trip: Trip, out: Path, *, title: str | None = None, webmap_item_id: str | None = None,
                 map_info: dict | None = None, map_pdf: Path | None = None,
                 map_image: MapImage | None = None, creator: str = "maptour-publisher") -> list[str]:
    """Write `trip` as a bundle: a folder, or a ZIP when `out` ends in .zip. Returns warnings."""
    out = Path(out)
    as_zip = out.name.lower().endswith(".zip")
    if out.exists() and (as_zip or any(out.iterdir())):
        raise BundleError(f"{out} already exists; write a bundle to a new path")
    warnings: list[str] = []
    stage = Path(tempfile.mkdtemp(prefix="trip-bundle-")) if as_zip else out
    try:
        (stage / "photos").mkdir(parents=True, exist_ok=True)
        used: dict[Path, str] = {}  # source photo -> bundle path
        names: set[str] = set()
        feats = []
        for pl in trip.places:
            pl.id = _place_id(pl)
            photos = []
            for ph in pl.photos:
                if ph not in used:
                    if not Path(ph).is_file():
                        warnings.append(f"'{pl.title}': photo {ph} not found; left out")
                        continue
                    name, n = Path(ph).name, 1
                    while name.lower() in names:
                        n += 1
                        name = f"{Path(ph).stem}-{n}{Path(ph).suffix}"
                    names.add(name.lower())
                    shutil.copy2(ph, stage / "photos" / name)
                    used[ph] = f"photos/{name}"
                obj = {"path": used[ph]}
                obj.update({k: v for k, v in pl.photo_meta.get(ph, {}).items()
                            if k in ("caption", "alt", "attribution", "taken") and v})
                photos.append(obj)
            props = {"id": pl.id, "kind": "place", "title": pl.title}
            if pl.description:
                props["description"] = pl.description
            if pl.time:
                props["time"] = _iso(pl.time)
            if photos:
                props["photos"] = photos
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [pl.lon, pl.lat]},
                          "properties": props})
        for ln in trip.lines:
            ln.id = _line_id(ln)
            segs = [seg for seg in ln.segments if len(seg) >= 2]
            if not segs:
                continue
            props = {"id": ln.id, "kind": ln.kind if ln.kind in ("track", "line", "area") else "track",
                     "name": ln.name}
            if ln.times and any(t for seg in ln.times for t in seg):
                times = [[_iso(t) for t in seg] for seg, s in zip(ln.times, ln.segments) if len(s) >= 2]
                props["coordinateProperties"] = {"times": times[0] if len(segs) == 1 else times}
            if props["kind"] == "area":
                geom = {"type": "Polygon", "coordinates": [[list(p) for p in seg] for seg in segs]}
            elif len(segs) == 1:
                geom = {"type": "LineString", "coordinates": [list(p) for p in segs[0]]}
            else:
                geom = {"type": "MultiLineString", "coordinates": [[list(p) for p in seg] for seg in segs]}
            feats.append({"type": "Feature", "geometry": geom, "properties": props})
        (stage / "trip.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": feats}, indent=1, ensure_ascii=False) + "\n",
            encoding="utf-8")
        (stage / "track.gpx").write_text(_gpx(trip, title or trip.title), encoding="utf-8")
        manifest = {"format": FORMAT, "version": VERSION, "title": title or trip.title,
                    "created": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "creator": {"name": creator, "version": __version__}}
        map_info = {k: v for k, v in (map_info or {}).items() if k not in ("pdf", "image")}
        if map_image is not None:
            check_map_image(map_image)
            name = "map" + (".png" if map_image.mime == "image/png" else ".jpg")
            shutil.copy2(map_image.path, stage / name)
            map_info["image"] = {"path": name, "width": map_image.width, "height": map_image.height,
                                 "corners": {k: list(getattr(map_image, k)) for k in ("nw", "ne", "se", "sw")}}
        if map_pdf is not None:
            if Path(map_pdf).is_file():
                shutil.copy2(map_pdf, stage / "map.pdf")
                map_info["pdf"] = "map.pdf"
            else:
                warnings.append(f"map PDF {map_pdf} not found; left out")
        if map_info:
            manifest["map"] = map_info
        if webmap_item_id:
            manifest["webmap_item_id"] = webmap_item_id
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
        if not used:
            (stage / "photos").rmdir()
        if as_zip:
            out.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
                for f in sorted(stage.rglob("*")):
                    if f.is_file():
                        # Photos are already compressed; store them as they are.
                        z.write(f, f.relative_to(stage).as_posix(),
                                compress_type=zipfile.ZIP_STORED if f.parent.name == "photos" else None)
    finally:
        if as_zip:
            shutil.rmtree(stage, ignore_errors=True)
    return warnings


def _gpx(trip: Trip, title: str) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="maptour-publisher" xmlns="http://www.topografix.com/GPX/1/1">',
           f"  <metadata><name>{escape(title)}</name></metadata>"]
    for pl in trip.places:
        out.append(f'  <wpt lat="{pl.lat}" lon="{pl.lon}">')
        if pl.time:
            out.append(f"    <time>{_iso(pl.time)}</time>")
        out.append(f"    <name>{escape(pl.title)}</name>")
        if pl.description:
            out.append(f"    <desc>{escape(pl.description)}</desc>")
        out.append("  </wpt>")
    for ln in trip.lines:
        out.append(f"  <trk><name>{escape(ln.name)}</name>")
        for i, seg in enumerate(ln.segments):
            if len(seg) < 2:
                continue
            times = ln.times[i] if i < len(ln.times) else []
            out.append("    <trkseg>")
            for j, (lon, lat) in enumerate(seg):
                t = times[j] if j < len(times) else None
                out.append(f'      <trkpt lat="{lat}" lon="{lon}">' + (f"<time>{_iso(t)}</time>" if t else "")
                           + "</trkpt>")
            out.append("    </trkseg>")
        out.append("  </trk>")
    out.append("</gpx>")
    return "\n".join(out) + "\n"


# --- reading -----------------------------------------------------------------------

GPS_ACCURACY_NOTE = re.compile(r"GPS accuracy ±[\d.,]+\s?(m|ft|yd|km|mi)")


def load_bundle(path: Path) -> Bundle:
    path = Path(path)
    if path.is_dir():
        root = path.resolve()
    else:
        # Resolved, like the photo paths read from the bundle: on Android the temp folder is reached through a link
        # (/data/data -> /data/user/0), and a path that is not resolved looks like it is outside the bundle.
        root = Path(tempfile.mkdtemp(prefix="trip-bundle-")).resolve()
        atexit.register(shutil.rmtree, root, True)
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                pp = PurePosixPath(info.filename)
                if pp.is_absolute() or ".." in pp.parts or "\\" in info.filename:
                    raise BundleError(f"{path}: entry {info.filename!r} escapes the bundle")
            z.extractall(root)
        # A ZIP may hold the bundle inside one top-level folder.
        if not (root / "manifest.json").exists():
            subs = [d for d in root.iterdir() if d.is_dir() and (d / "manifest.json").exists()]
            if len(subs) == 1:
                root = subs[0]
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BundleError(f"{path}: no readable manifest.json ({e})") from e
    if manifest.get("format") != FORMAT:
        raise BundleError(f"{path}: manifest format is {manifest.get('format')!r}, not {FORMAT!r}")
    if manifest.get("version") != VERSION:
        raise BundleError(f"{path}: trip bundle version {manifest.get('version')!r} is not supported "
                          f"(this publisher reads version {VERSION})")
    from .trip import load_trip_geojson
    trip = load_trip_geojson(root / "trip.geojson")
    trip.title = str(manifest.get("title") or trip.title)
    declination = manifest.get("magneticDeclination")
    if isinstance(declination, (int, float)) and -180 <= declination <= 180:
        trip.declination = float(declination)
    warnings = []
    for pl in trip.places:
        # Geo Trail Maps, and PathCast before 2026-12-05, put the fix's accuracy in a new point's
        # notes, which would become the place's description in the tour.
        if GPS_ACCURACY_NOTE.fullmatch(pl.description.strip()):
            warnings.append(f"'{pl.title}': description {pl.description.strip()!r} is the app's GPS note; left out")
            pl.description = ""
        kept = []
        for ph in pl.photos:
            try:
                ph.relative_to(root)
            except ValueError:
                raise BundleError(f"'{pl.title}': photo path {ph} escapes the bundle") from None
            if ph.is_file():
                kept.append(ph)
            else:
                warnings.append(f"'{pl.title}': {ph.relative_to(root).as_posix()} is listed but missing")
        pl.photos = kept
    map_pdf = None
    declared = (manifest.get("map") or {}).get("pdf")
    if declared:
        candidate = (root / declared).resolve()
        if not candidate.is_relative_to(root.resolve()):
            raise BundleError(f"map PDF path {declared!r} escapes the bundle")
        if candidate.is_file():
            map_pdf = candidate
        else:
            warnings.append(f"the manifest lists a map PDF, {declared}, but it is missing")
    map_image = None
    declared_image = (manifest.get("map") or {}).get("image")
    if declared_image:
        try:
            p = (root / declared_image["path"]).resolve()
            if not p.is_relative_to(root.resolve()):
                raise BundleError(f"map image path {declared_image['path']!r} escapes the bundle")
            if not p.is_file():
                raise MapImageError(f"{declared_image['path']} is listed but missing")
            c = declared_image["corners"]
            w, h = image_size(p)
            if (declared_image.get("width"), declared_image.get("height")) != (w, h):
                raise MapImageError(f"the manifest says {declared_image.get('width')}x{declared_image.get('height')} "
                                    f"but the image is {w}x{h}")
            map_image = MapImage(p, w, h, *(tuple(float(v) for v in c[k]) for k in ("nw", "ne", "se", "sw")))
            check_map_image(map_image)
        except (KeyError, TypeError, IndexError, ValueError) as e:
            if isinstance(e, BundleError):
                raise
            warnings.append(f"the map image in the manifest can't be used: {e}")
            map_image = None
    return Bundle(manifest=manifest, trip=trip, root=root, warnings=warnings, map_pdf=map_pdf,
                  map_image=map_image)
