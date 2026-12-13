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
    id: str = ""  # trip-bundle UUID; empty until a bundle is written or read
    # Per-photo extras from a trip bundle (caption, alt, taken), keyed by the photo path.
    photo_meta: dict[Path, dict] = field(default_factory=dict)


@dataclass
class TrackLine:
    name: str
    # Each segment is a list of (lon, lat) pairs.
    segments: list[list[tuple[float, float]]]
    # Optional, parallel to `segments`: the UTC time of each point (None where unknown).
    times: list[list[datetime | None]] = field(default_factory=list)
    id: str = ""
    kind: str = "track"  # trip bundle: track (GPS), line (drawn) or area


@dataclass
class Trip:
    title: str
    places: list[Place]
    lines: list[TrackLine]
    # Degrees east of true north that magnetic north lay where the trip was; None if not known.
    declination: float | None = None


@dataclass
class PhotoMatch:
    photo: Path
    place: Place | None
    reason: str
    info: PhotoInfo | None = None
    taken: datetime | None = None  # aware, UTC


def load_trip(path: Path) -> Trip:
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path}: no such file or folder (check the name, or give its full path, "
                         f"e.g. ~/Downloads/…)")
    if path.suffix.lower() == ".gpx":
        return load_gpx(path)
    if path.suffix.lower() in (".geojson", ".json"):
        return load_trip_geojson(path)
    from .bundle import is_bundle, load_bundle
    if is_bundle(path):
        return load_bundle(path).trip
    if path.name.lower().endswith(".zip"):
        raise ValueError(f"{path}: not a readable ZIP file (an incomplete download or copy?)")
    if path.is_dir():
        raise ValueError(f"{path}: a folder without manifest.json, so not a trip bundle")
    raise ValueError(f"{path}: expected a .gpx, .geojson, .trip.zip or trip bundle folder")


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
            times: list[list[datetime | None]] = []
            groups = [s for s in c if _local(s.tag) == "trkseg"] if kind == "trk" else [c]
            pt_tag = "trkpt" if kind == "trk" else "rtept"
            for g in groups:
                pts = [p for p in g if _local(p.tag) == pt_tag]
                if len(pts) >= 2:
                    segs.append([(float(p.get("lon")), float(p.get("lat"))) for p in pts])
                    times.append([_parse_time(_child_text(p, "time")) for p in pts])
            if segs:
                lines.append(TrackLine(name=_child_text(c, "name") or f"Line {len(lines) + 1}",
                                       segments=segs, times=times))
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
            photos, meta = [], {}
            for ph in p.get("photos") or []:
                # Old trip.geojson: a list of paths. Trip bundle: a list of {path, caption, alt, taken}.
                rel = ph if isinstance(ph, str) else ph.get("path", "")
                full = _inside(base, rel)
                photos.append(full)
                if isinstance(ph, dict):
                    meta[full] = {k: v for k, v in ph.items() if k != "path"}
            places.append(Place(
                title=str(p.get("title") or f"Place {len(places) + 1}"),
                description=str(p.get("description") or ""),
                lat=float(lat), lon=float(lon),
                time=_parse_time(str(p.get("time") or "")),
                photos=photos, id=str(p.get("id") or ""), photo_meta=meta,
            ))
        elif g.get("type") in ("LineString", "MultiLineString", "Polygon"):
            segs = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
            raw_t = (p.get("coordinateProperties") or {}).get("times")
            times: list[list[datetime | None]] = []
            if isinstance(raw_t, list) and raw_t:
                per_seg = [raw_t] if g["type"] == "LineString" else raw_t
                times = [[_parse_time(str(t or "")) for t in seg] for seg in per_seg]
            lines.append(TrackLine(str(p.get("name") or f"Line {len(lines) + 1}"),
                                   [[(float(x), float(y)) for x, y, *_ in seg] for seg in segs],
                                   times=times, id=str(p.get("id") or ""),
                                   kind=str(p.get("kind") or ("area" if g["type"] == "Polygon" else "track"))))
    return Trip(title=str(doc.get("title") or Path(path).stem), places=places, lines=lines)


def _inside(base: Path, rel: str) -> Path:
    """Resolve a relative path from a trip file; absolute paths are allowed only in old trip.geojson."""
    p = Path(rel)
    return (p if p.is_absolute() else base / p).resolve()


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
            results.append(PhotoMatch(ph, None, "no capture time in the photo's EXIF", info))
            continue
        if not timed:
            results.append(PhotoMatch(ph, None, "no place in the trip has a time", info, taken))
            continue
        best = min(timed, key=lambda pl: abs(pl.time - taken))
        gap = abs(best.time - taken)
        if gap > window:
            results.append(PhotoMatch(ph, None, f"nearest place '{best.title}' is {_fmt(gap)} away", info, taken))
            continue
        best.photos.append(ph)
        results.append(PhotoMatch(ph, best, f"taken {_fmt(gap)} from the place's time", info, taken))
    for pl in trip.places:
        pl.photos.sort(key=lambda p: p.name)
    return results


def _fmt(d: timedelta) -> str:
    s = int(d.total_seconds())
    return f"{s // 60} min {s % 60} s"


def position_at(trip: Trip, when: datetime, window: timedelta) -> tuple[float, float] | None:
    """(lon, lat) on the timed track at `when`, linearly interpolated between track points.

    Outside the track's time span, the nearest end point is used if it is within
    `window`; otherwise None.
    """
    pts = sorted(((t, lon, lat) for ln in trip.lines for seg, ts in zip(ln.segments, ln.times)
                  for (lon, lat), t in zip(seg, ts) if t is not None), key=lambda x: x[0])
    if not pts:
        return None
    if when <= pts[0][0]:
        return (pts[0][1], pts[0][2]) if pts[0][0] - when <= window else None
    if when >= pts[-1][0]:
        return (pts[-1][1], pts[-1][2]) if when - pts[-1][0] <= window else None
    for (t0, x0, y0), (t1, x1, y1) in zip(pts, pts[1:]):
        if t0 <= when <= t1:
            f = (when - t0) / (t1 - t0) if t1 > t0 else 0.0
            return (x0 + f * (x1 - x0), y0 + f * (y1 - y0))
    return None


def add_photo_places(trip: Trip, matches: list[PhotoMatch], display_tz: tzinfo,
                     window: timedelta) -> None:
    """Turn every unmatched photo into a place of its own, then put the places in time order.

    The place goes at the photo's GPS position or, without one, where the timed
    track was when the photo was taken. Its title is "Photo HH:MM" in
    `display_tz`, for the owner to rename in the builder or in trip.geojson.
    """
    for m in matches:
        if m.place is not None:
            continue
        info = m.info or read_photo_info(m.photo)
        if info.lat is not None and info.lon is not None:
            lon, lat, how = info.lon, info.lat, "the photo's GPS position"
        elif m.taken is not None and (pos := position_at(trip, m.taken, window)) is not None:
            (lon, lat), how = pos, "the track position at the photo's time"
        else:
            m.reason += "; no GPS in the photo and no track position at its time, so it is not used"
            continue
        title = f"Photo {m.taken.astimezone(display_tz):%H:%M}" if m.taken else m.photo.stem
        place = Place(title=title, description="", lat=lat, lon=lon, time=m.taken, photos=[m.photo])
        trip.places.append(place)
        m.place = place
        m.reason = f"new place at {how}"
    if trip.places and all(pl.time is not None for pl in trip.places):
        trip.places.sort(key=lambda pl: pl.time)


def move_place(trip: Trip, spec: str, display_tz: tzinfo) -> str:
    """Move one place, chosen by photo file name or by title. Returns a one-line description.

    `spec` is `NAME=LAT,LON` (decimal degrees) or `NAME=@TIME`, which puts the
    place where the timed track was at TIME. TIME is `HH:MM` or `HH:MM:SS` in
    `display_tz` on the date of the trip's track (or of the place's own time),
    or a full ISO 8601 date-time. Moving to a track time also sets the place's
    time, so the place takes its new position in the tour order.
    """
    name, sep, where = spec.rpartition("=")
    name, where = name.strip(), where.strip()
    if not sep or not name or not where:
        raise ValueError(f"--move {spec!r}: expected NAME=LAT,LON or NAME=@HH:MM")
    hits = [pl for pl in trip.places if any(p.name == name for p in pl.photos)] \
        or [pl for pl in trip.places if pl.title == name]
    if not hits:
        raise ValueError(f"--move {spec!r}: no place has a photo or title called {name!r}")
    if len(hits) > 1:
        raise ValueError(f"--move {spec!r}: {len(hits)} places match {name!r}; use a photo file name")
    place = hits[0]
    if where.startswith("@"):
        when = _move_time(trip, place, where[1:], display_tz)
        pos = position_at(trip, when, timedelta(0))
        if pos is None:
            raise ValueError(f"--move {spec!r}: the track has no timed position at {when.isoformat()}")
        place.lon, place.lat = pos
        place.time = when
        desc = f"moved '{place.title}' to the track position at {when.astimezone(display_tz):%H:%M:%S}"
    else:
        try:
            lat_s, lon_s = where.split(",")
            lat, lon = float(lat_s), float(lon_s)
        except ValueError:
            raise ValueError(f"--move {spec!r}: expected LAT,LON in decimal degrees") from None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"--move {spec!r}: LAT,LON out of range (is it LON,LAT?)")
        place.lat, place.lon = lat, lon
        desc = f"moved '{place.title}' to {lat:.6f},{lon:.6f}"
    if trip.places and all(pl.time is not None for pl in trip.places):
        trip.places.sort(key=lambda pl: pl.time)
    return desc


def parse_window_time(trip: Trip, text: str, display_tz: tzinfo, end: bool) -> datetime:
    """A --from/--to value as UTC: a full date-time, a date (start or end of that day), or HH:MM[:SS].

    HH:MM takes its date from the trip, and only when everything timed in the trip is on one
    local day; otherwise it's ambiguous and the message lists the days found.
    """
    text = text.strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        day = datetime.fromisoformat(text).replace(tzinfo=display_tz)
        return (day + timedelta(days=1) - timedelta(microseconds=1) if end else day).astimezone(timezone.utc)
    if "T" in text or " " in text or "-" in text[1:]:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=display_tz)).astimezone(timezone.utc)
    parts = text.split(":")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        raise ValueError(f"time {text!r}: expected HH:MM, HH:MM:SS, YYYY-MM-DD or YYYY-MM-DDTHH:MM")
    times = [t for ln in trip.lines for ts in ln.times for t in ts if t is not None]
    times += [pl.time for pl in trip.places if pl.time is not None]
    days = sorted({t.astimezone(display_tz).date() for t in times})
    if not days:
        raise ValueError(f"time {text!r}: the trip has no times to take a date from; give a full date-time")
    if len(days) > 1:
        raise ValueError(f"time {text!r}: the trip spans {', '.join(d.isoformat() for d in days)}; "
                         f"give the date too, e.g. {days[-1].isoformat()}T{text}")
    h, m, sec = (int(x) for x in parts + ["0"] * (3 - len(parts)))
    d = days[0]
    return datetime(d.year, d.month, d.day, h, m, sec, tzinfo=display_tz).astimezone(timezone.utc)


def trim_trip(trip: Trip, start: datetime | None, end: datetime | None, display_tz: tzinfo) -> list[str]:
    """Keeps only what falls between [start] and [end] (UTC, inclusive); returns what it did, one line each.

    Track points are kept by time; a point without a time goes with the timed point before it
    (or after it, at a segment's start), and a segment is cut where the kept run breaks. Lines
    with no times at all (drawn lines, areas) and places with no time are kept, with a warning.
    """
    def inside(t: datetime) -> bool:
        return (start is None or t >= start) and (end is None or t <= end)

    def local(t: datetime) -> str:
        return t.astimezone(display_tz).strftime("%Y-%m-%d %H:%M")

    notes: list[str] = []
    kept_places = []
    for pl in trip.places:
        if pl.time is None:
            kept_places.append(pl)
            notes.append(f"warning: kept place '{pl.title}': it has no time")
        elif inside(pl.time):
            kept_places.append(pl)
        else:
            notes.append(f"dropped place '{pl.title}' ({local(pl.time)}"
                         f"{f', {len(pl.photos)} photo(s)' if pl.photos else ''})")
    trip.places = kept_places

    kept_lines = []
    for ln in trip.lines:
        if not any(t is not None for ts in ln.times for t in ts):
            kept_lines.append(ln)
            notes.append(f"warning: kept {ln.kind} '{ln.name}': it has no times")
            continue
        segs, tims, last = [], [], None  # last: whether the latest timed point was inside
        for si, seg in enumerate(ln.segments):
            ts = ln.times[si] if si < len(ln.times) else [None] * len(seg)
            flags = []
            for t in ts:
                if t is not None:
                    last = inside(t)
                flags.append(last)
            first = next((f for f in flags if f is not None), False)
            flags = [first if f is None else f for f in flags]
            run_p, run_t = [], []
            for p, t, keep in zip(seg, ts, flags):
                if keep:
                    run_p.append(p)
                    run_t.append(t)
                    continue
                if len(run_p) >= 2:
                    segs.append(run_p)
                    tims.append(run_t)
                run_p, run_t = [], []
            if len(run_p) >= 2:
                segs.append(run_p)
                tims.append(run_t)
        total = sum(len(s) for s in ln.segments)
        kept = sum(len(s) for s in segs)
        if not segs:
            notes.append(f"dropped {ln.kind} '{ln.name}' (all {total} points outside the window)")
            continue
        if kept < total:
            kept_times = [t for ts in tims for t in ts if t is not None]
            span = f", {local(kept_times[0])} to {local(kept_times[-1])}" if kept_times else ""
            notes.append(f"trimmed {ln.kind} '{ln.name}': kept {kept} of {total} points{span}")
        ln.segments, ln.times = segs, tims
        kept_lines.append(ln)
    trip.lines = kept_lines
    return notes


def _move_time(trip: Trip, place: Place, text: str, display_tz: tzinfo) -> datetime:
    if "T" in text or "-" in text[1:]:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=display_tz)).astimezone(timezone.utc)
    parts = text.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"time {text!r}: expected HH:MM or HH:MM:SS")
    track_times = sorted(t for ln in trip.lines for ts in ln.times for t in ts if t is not None)
    ref = place.time or (track_times[0] if track_times else None)
    if ref is None:
        raise ValueError(f"time {text!r}: no date to apply it to; give a full date-time")
    day = ref.astimezone(display_tz).date()
    h, m, sec = (int(x) for x in parts + ["0"] * (3 - len(parts)))
    return datetime(day.year, day.month, day.day, h, m, sec, tzinfo=display_tz).astimezone(timezone.utc)
