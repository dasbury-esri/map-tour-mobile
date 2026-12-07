"""Export a trip as a MapLibre storytelling site (prototype).

Written for the template https://github.com/digidem/maplibre-storymap (it reads `config.js` and a map style).
The output is a static folder: the story's text, a map style holding the field-map picture, the track and the
places, and copies of the photos with their metadata removed. The trip bundle is only read.

See docs/open-storytelling-tools-review.md.
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import struct
import zlib
from pathlib import Path

from .exif import _read_exif, PhotoInfo
from .story import drawn_segment

PLACE_SCALE = 10000  # the map scale the ArcGIS tour uses for each place
# The template's header has a dark background but takes the light theme's dark text.
STYLE_FIXES = "<style>#header, #header h1, #header p { color: #fafafa; }</style>\n"
# The locator map at the lower right. The template draws it with the story's own style at a continent-wide zoom; these
# changes to the copied page let config.js give it a plain basemap and a regional zoom.
LOCATOR_ZOOM = 9
LOCATOR_PATCHES = (
    ("style: config.style, //hosted style id", "style: config.insetStyle || config.style, //hosted style id"),
    ("zoom: 3, // starting zoom", "zoom: config.insetZoom || 3, // starting zoom"),
    ("insetMap.flyTo({ center: chapter.location.center, zoom: 3 });",
     "insetMap.flyTo({ center: chapter.location.center, zoom: config.insetZoom || 3 });"),
)
TEMPLATE_FILES = ("index.html", "sources.js", "dist", "LICENSE")
OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_CREDIT = "© OpenStreetMap contributors"


def strip_jpeg(data: bytes) -> bytes:
    """A copy of a JPEG without EXIF, XMP, IPTC or comments (so no GPS position or time), keeping the orientation."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    orientation, kept, i = 1, [], 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError("broken JPEG header")
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker == 0xDA:  # start of scan: the picture itself follows
            break
        end = i + 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        segment = data[i:end]
        if marker == 0xE1 and segment[4:10] == b"Exif\x00\x00":
            orientation = _read_exif(segment[10:], PhotoInfo())
        # Keep JFIF (APP0), the colour profile (APP2 ICC_PROFILE), Adobe's colour marker (APP14) and everything
        # that is not an application or comment segment.
        if (not (0xE0 <= marker <= 0xEF or marker == 0xFE) or marker in (0xE0, 0xEE)
                or (marker == 0xE2 and segment[4:16] == b"ICC_PROFILE\x00")):
            kept.append(segment)
        i = end
    else:
        raise ValueError("JPEG without picture data")
    if orientation != 1:
        tiff = b"MM\x00\x2a\x00\x00\x00\x08" + struct.pack(">HHHIHHI", 1, 0x0112, 3, 1, orientation, 0, 0)
        kept.insert(0, b"\xff\xe1" + struct.pack(">H", 2 + 6 + len(tiff)) + b"Exif\x00\x00" + tiff)
    # Anything after the end-of-image marker (some phones append more pictures there) is dropped.
    end = data.find(b"\xff\xd9", i)
    return b"\xff\xd8" + b"".join(kept) + (data[i:end + 2] if end >= 0 else data[i:])


def strip_png(data: bytes) -> bytes:
    """A copy of a PNG without its text, time and EXIF chunks."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    out, i = [data[:8]], 8
    while i + 12 <= len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        chunk = data[i:i + 12 + length]
        if chunk[4:8] not in (b"tEXt", b"zTXt", b"iTXt", b"tIME", b"eXIf"):
            if zlib.crc32(chunk[4:-4]) != struct.unpack(">I", chunk[-4:])[0]:
                raise ValueError("broken PNG")
            out.append(chunk)
        i += 12 + length
    return b"".join(out)


def _clean_copy(source: Path, target: Path) -> None:
    data = source.read_bytes()
    target.write_bytes(strip_png(data) if data[:4] == b"\x89PNG" else strip_jpeg(data))


def _paragraphs(text: str) -> str:
    parts = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    return "".join(f"<span style='display:block;margin:0 0 .8em'>{html.escape(p).replace(chr(10), '<br>')}</span>"
                   for p in parts)


def _figure(src: str, meta: dict) -> str:
    # The template's own `image` field has no alt text and takes one picture, so pictures go in the story text.
    notes = [html.escape(meta[k]) for k in ("caption",) if meta.get(k)]
    credit = str(meta.get("attribution") or "").strip()
    if credit:  # the app writes "Photo: name"; a typed name alone gets the same label
        labelled = re.match(r"(?i)(photo|credit)\b\s*:", credit)
        notes.append(html.escape(credit if labelled else "Photo: " + credit))
    caption = f"<em style='display:block;font-size:.85em'>{' · '.join(notes)}</em>" if notes else ""
    return (f"<img src='{src}' alt='{html.escape(meta.get('alt') or '', quote=True)}' "
            f"style='width:100%;margin:.4em 0'>{caption}")


def _place_zoom(latitude: float) -> float:
    """The MapLibre zoom (512-pixel tiles, 96 dpi screen) that shows about 1:PLACE_SCALE at this latitude."""
    return round(math.log2(78271.5 * math.cos(math.radians(latitude)) / (PLACE_SCALE * 0.0254 / 96)), 2)


def _zoom_for(west: float, south: float, east: float, north: float) -> float:
    """A zoom at which the box fits a window about 800 by 500 pixels, no closer than a place."""
    middle = math.cos(math.radians((south + north) / 2))
    across = math.log2(360 * 800 / (512 * max(east - west, 1e-6)))
    down = math.log2(360 * 500 * middle / (512 * max(north - south, 1e-6)))
    return round(max(2.0, min(_place_zoom((south + north) / 2), min(across, down) - 0.3)), 2)


def _chapter(ident: str, title: str, body: str, center: list[float], zoom: float) -> dict:
    return {"id": ident, "alignment": "left", "hidden": False, "title": title, "description": body,
            "location": {"center": center, "zoom": zoom, "pitch": 0, "bearing": 0},
            "mapInteractive": False, "onChapterEnter": [], "onChapterExit": []}


def export(bundle, out: Path, template: Path | None = None, smooth_m: float = 30) -> list[str]:
    """Write the site for `bundle` (a loaded trip bundle) into the new folder `out`. Returns notes for the user."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out}: not empty; give a new folder")
    if template:
        missing = [n for n in ("index.html", "dist") if not (Path(template) / n).exists()]
        if missing:
            raise ValueError(f"{template}: not a copy of the maplibre-storymap template (no {', '.join(missing)})")
    trip, notes = bundle.trip, []
    (out / "map").mkdir(parents=True, exist_ok=True)
    (out / "photos").mkdir()

    lines = []
    for line in trip.lines:
        for index, segment in enumerate(line.segments):
            if len(segment) > 1:
                points = drawn_segment(line, index, smooth_m, remove_stops=smooth_m > 0)
                lines.append([[round(x, 6), round(y, 6)] for x, y in points])
    places = sorted(trip.places, key=lambda p: (p.time is None, p.time.timestamp() if p.time else 0))
    everything = [pt for seg in lines for pt in seg] + [[p.lon, p.lat] for p in places]
    if not everything:
        raise ValueError("the trip has no places and no track")
    west, east = min(p[0] for p in everything), max(p[0] for p in everything)
    south, north = min(p[1] for p in everything), max(p[1] for p in everything)

    sources = {"osm": {"type": "raster", "tiles": [OSM_TILES], "tileSize": 256, "maxzoom": 19,
                       "attribution": OSM_CREDIT}}
    layers = [{"id": "osm", "type": "raster", "source": "osm"}]
    if bundle.map_image:
        m = bundle.map_image
        name = "field-map" + m.path.suffix.lower()
        _clean_copy(m.path, out / "map" / name)
        sources["field-map"] = {"type": "image", "url": f"map/{name}",
                                "coordinates": [list(m.nw), list(m.ne), list(m.se), list(m.sw)]}
        layers.append({"id": "field-map", "type": "raster", "source": "field-map"})
    if lines:
        sources["track"] = {"type": "geojson", "data": {"type": "Feature", "properties": {},
                            "geometry": {"type": "MultiLineString", "coordinates": lines}}}
        layers.append({"id": "track", "type": "line", "source": "track",
                       "layout": {"line-cap": "round", "line-join": "round"},
                       "paint": {"line-color": "#d62728", "line-width": 4}})
    if places:
        sources["places"] = {"type": "geojson", "data": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [p.lon, p.lat]}}
            for p in places]}}
        layers.append({"id": "places", "type": "circle", "source": "places",
                       "paint": {"circle-radius": 6, "circle-color": "#ffffff", "circle-stroke-width": 3,
                                 "circle-stroke-color": "#d62728"}})
    style = {"version": 8, "sources": sources, "layers": layers}

    chapters = [_chapter("overview", trip.title, _paragraphs(f"{len(places)} places along the way." if places else
                                                             "The route."),
                         [round((west + east) / 2, 6), round((south + north) / 2, 6)],
                         _zoom_for(west, south, east, north))]
    count = 0
    for n, place in enumerate(places, 1):
        body = _paragraphs(place.description)
        for photo in place.photos:
            count += 1
            name = f"{count:03d}{'.png' if photo.suffix.lower() == '.png' else '.jpg'}"
            try:
                _clean_copy(photo, out / "photos" / name)
            except (OSError, ValueError) as e:
                notes.append(f"left out a photo of '{place.title}' ({photo.name}): {e}")
                continue
            body += _figure(f"photos/{name}", place.photo_meta.get(photo, {}))
        chapters.append(_chapter(f"place-{n}", place.title or f"Place {n}", body, [place.lon, place.lat], _place_zoom(place.lat)))

    config = {"style": "map/style.json", "showMarkers": False, "theme": "light", "inset": True,
              "insetStyle": "map/locator.json", "insetZoom": LOCATOR_ZOOM,
              "use3dTerrain": False, "useCustomLayers": False, "title": trip.title,
              "footer": html.escape(f"Map data {OSM_CREDIT}."), "chapters": chapters}
    (out / "config.js").write_text("var config = " + json.dumps(config, indent=1, ensure_ascii=True) + ";\n")
    (out / "map" / "style.json").write_text(json.dumps(style))
    (out / "map" / "locator.json").write_text(json.dumps(
        {"version": 8, "sources": {"osm": sources["osm"]}, "layers": [{"id": "osm", "type": "raster", "source": "osm"}]}))
    (out / "sources.js").write_text("var externalData = {sources: [], layers: []};\n")
    if template:
        for name in TEMPLATE_FILES:
            source = Path(template) / name
            if name == "sources.js" or not source.exists():
                continue
            if source.is_dir():
                shutil.copytree(source, out / name)
            else:
                shutil.copy(source, out / name)
        page = out / "index.html"
        text = page.read_text(encoding="utf-8")
        if "</head>" in text:
            text = text.replace("</head>", STYLE_FIXES + "</head>", 1)
        else:
            notes.append("the template's page has no </head>: its header colours were left as they are")
        if all(text.count(old) == 1 for old, _ in LOCATOR_PATCHES):
            for old, new in LOCATOR_PATCHES:
                text = text.replace(old, new)
        else:
            notes.append("the template's page has changed: its locator map keeps the story's style and a wide zoom")
        page.write_text(text, encoding="utf-8")
    else:
        notes.append("no --template given: copy the template's index.html and dist/ into the folder")
    notes.append("photos are copied at full size with their metadata (position, time) removed")
    notes.append("the basemap is OpenStreetMap's public tile server: light use only")
    return notes
