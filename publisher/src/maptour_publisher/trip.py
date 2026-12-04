"""A trip: places (points with a title, notes, optional time and photos) and track lines.

A trip is read from a GPX file (as Geo Trail Maps exports it: waypoints are
places, every <trk> is a line) or from an editable `trip.geojson`. Photos can be
matched to places by the time they were taken.

`trip.geojson` is the hand-editable precursor of the trip bundle in
docs/decisions/ADR-002-architecture.md: one FeatureCollection whose Point
features have `title`, `description`, `time` (ISO 8601) and `photos` (paths
relative to the file), and whose LineString features are track lines.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

from .exif import PhotoInfo, read_photo_info

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}


@dataclass
class Place:
    title: str
    description: str
    lat: float
    lon: float
    time: datetime | None = None  # aware, UTC
    photos: list[Path] = field(default_factory=list)


@dataclass
class TrackLine:
    name: str
    # Each segment is a list of (lon, lat) pairs.
    segments: list[list[tuple[float, float]]]


@dataclass
class Trip:
    title: str
    places: list[Place]
    lines: list[TrackLine]


@dataclass
class PhotoMatch:
    photo: Path
    place: Place | None
    reason: str


def load_trip(path: Path) -> Trip:
    path = Path(path)
    if path.suffix.lower() == ".gpx":
        return load_gpx(path)
    if path.suffix.lower() in (".geojson", ".json"):
        return load_trip_geojson(path)
    raise ValueError(f"{path}: expected a .gpx or .geojson file")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(el: ET.Element, name: str) -> str:
    for c in el:
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def _parse_time(s: str) -> datetime | None:
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def load_gpx(path: Path) -> Trip:
    root = ET.parse(path).getroot()
    title = ""
    for c in root:
        if _local(c.tag) == "metadata":
            title = _child_text(c, "name")
    places: list[Place] = []
    lines: list[TrackLine] = []
    for c in root:
        kind = _local(c.tag)
        if kind == "wpt":
            n = len(places) + 1
            places.append(Place(
                title=_child_text(c, "name") or f"Place {n}",
                description=_child_text(c, "desc") or _child_text(c, "cmt"),
                lat=float(c.get("lat")),
                lon=float(c.get("lon")),
                time=_parse_time(_child_text(c, "time")),
            ))
        elif kind in ("trk", "rte"):
            segs: list[list[tuple[float, float]]] = []
            if kind == "trk":
                for s in c:
                    if _local(s.tag) == "trkseg":
                        pts = [(float(p.get("lon")), float(p.get("lat"))) for p in s if _local(p.tag) == "trkpt"]
                        if len(pts) >= 2:
                            segs.append(pts)
            else:
                pts = [(float(p.get("lon")), float(p.get("lat"))) for p in c if _local(p.tag) == "rtept"]
                if len(pts) >= 2:
                    segs.append(pts)
            if segs:
                lines.append(TrackLine(name=_child_text(c, "name") or f"Line {len(lines) + 1}", segments=segs))
    return Trip(title=title or Path(path).stem, places=places, lines=lines)


def load_trip_geojson(path: Path) -> Trip:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    base = Path(path).parent
    places: list[Place] = []
    lines: list[TrackLine] = []
    for f in doc.get("features", []):
        g = f.get("geometry") or {}
        p = f.get("properties") or {}
        if g.get("type") == "Point":
            lon, lat = g["coordinates"][:2]
            places.append(Place(
                title=str(p.get("title") or f"Place {len(places) + 1}"),
                description=str(p.get("description") or ""),
                lat=float(lat), lon=float(lon),
                time=_parse_time(str(p.get("time") or "")),
                photos=[(base / ph).resolve() for ph in p.get("photos") or []],
            ))
        elif g.get("type") == "LineString":
            lines.append(TrackLine(str(p.get("name") or f"Line {len(lines) + 1}"),
                                   [[(float(x), float(y)) for x, y, *_ in g["coordinates"]]]))
        elif g.get("type") == "MultiLineString":
            lines.append(TrackLine(str(p.get("name") or f"Line {len(lines) + 1}"),
                                   [[(float(x), float(y)) for x, y, *_ in seg] for seg in g["coordinates"]]))
    return Trip(title=str(doc.get("title") or Path(path).stem), places=places, lines=lines)


def write_trip_geojson(trip: Trip, path: Path) -> None:
    path = Path(path)
    base = path.parent.resolve()

    def rel(p: Path) -> str:
        try:
            return Path(p).resolve().relative_to(base).as_posix()
        except ValueError:
            return Path(p).resolve().as_posix()

    feats = []
    for pl in trip.places:
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [pl.lon, pl.lat]},
                      "properties": {"title": pl.title, "description": pl.description,
                                     "time": pl.time.isoformat().replace("+00:00", "Z") if pl.time else None,
                                     "photos": [rel(p) for p in pl.photos]}})
    for ln in trip.lines:
        feats.append({"type": "Feature",
                      "geometry": {"type": "MultiLineString",
                                   "coordinates": [[list(pt) for pt in seg] for seg in ln.segments]},
                      "properties": {"name": ln.name}})
    doc = {"type": "FeatureCollection", "title": trip.title, "features": feats}
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def list_photos(photos_dir: Path) -> list[Path]:
    return sorted(p for p in Path(photos_dir).iterdir()
                  if p.is_file() and p.suffix.lower() in PHOTO_SUFFIXES)


def attach_photos_by_time(trip: Trip, photos: list[Path], assumed_tz: tzinfo,
                          window: timedelta) -> list[PhotoMatch]:
    """Attach each photo to the place whose time is closest to when the photo was taken.

    A photo matches only if a timed place lies within `window` of it. Photos with
    no capture time, or nothing close enough, are returned unmatched (with the
    reason) and are not attached anywhere.
    """
    timed = [pl for pl in trip.places if pl.time is not None]
    results: list[PhotoMatch] = []
    for ph in photos:
        info: PhotoInfo = read_photo_info(ph)
        taken = info.taken_utc(assumed_tz)
        if taken is None:
            results.append(PhotoMatch(ph, None, "no capture time in the photo's EXIF"))
            continue
        if not timed:
            results.append(PhotoMatch(ph, None, "no place in the trip has a time"))
            continue
        best = min(timed, key=lambda pl: abs(pl.time - taken))
        gap = abs(best.time - taken)
        if gap > window:
            results.append(PhotoMatch(ph, None, f"nearest place '{best.title}' is {_fmt(gap)} away"))
            continue
        best.photos.append(ph)
        results.append(PhotoMatch(ph, best, f"taken {_fmt(gap)} from the place's time"))
    for pl in trip.places:
        pl.photos.sort(key=lambda p: p.name)
    return results


def _fmt(d: timedelta) -> str:
    s = int(d.total_seconds())
    return f"{s // 60} min {s % 60} s"
