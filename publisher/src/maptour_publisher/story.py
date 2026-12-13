"""Build the StoryMaps draft document (a guided Map Tour) and the track web map.

The story structure follows the S1 fixture
(publisher/tests/fixtures/s1-guided-tour-2026-12-03/), which was captured from
a tour the owner built by hand in the StoryMaps builder. Esri does not document
this schema.

The tour map's web map basemap reference matches the S1b fixture
(publisher/tests/fixtures/s1b-guided-tour-webmap-2026-12-03/), captured from
the builder.

UNVERIFIED:
- The web map JSON for the track. It is written from the web map specification
  (feature collection in Web Mercator); no captured example backs it yet.
"""

from __future__ import annotations

import html
import math
import random
import string
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .cone import cone_layer, cones
from .exif import read_photo_info
from .geom import collapse_stops, smooth_line
from .mapimage import MapImage, media_layer, resource_name
from .trip import Trip

MAX_PLACES = 100          # builder limit for a tour built from places
MAX_IMAGES_PER_PLACE = 5  # builder limit for media per place
# The builder writes defaultScale 10000 into a tour map when it publishes (story
# efe8ae1048ae4489a12b57ac23455b85, 2026-12-03); places open at this scale.
DEFAULT_PLACE_SCALE = 10000

WEBMAP_ITEM_PLACEHOLDER = "{{WEBMAP_ITEM_ID}}"


class IdFactory:
    """Builder-style ids: n-XXXXXX for nodes, r-XXXXXX for resources, UUIDs for tour geometries."""

    _ALPHABET = string.ascii_letters + string.digits

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self._used: set[str] = set()

    def _short(self, prefix: str) -> str:
        while True:
            s = prefix + "".join(self._rng.choice(self._ALPHABET) for _ in range(6))
            if s not in self._used:
                self._used.add(s)
                return s

    def node(self) -> str:
        return self._short("n-")

    def resource(self) -> str:
        return self._short("r-")

    def geometry(self) -> str:
        return str(uuid.UUID(int=self._rng.getrandbits(128), version=4))

    def resource_file(self, suffix: str) -> str:
        name = "".join(self._rng.choice(self._ALPHABET + "_-") for _ in range(21))
        return name + suffix


@dataclass
class StoryBuild:
    draft: dict
    webmap: dict | None
    # (source photo path, resource file name) for every photo the draft references
    uploads: list[tuple[Path, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # (source file, resource file name) for web map resources, kept in the "media" folder
    webmap_media: list[tuple[Path, str]] = field(default_factory=list)


def _html_text(text: str) -> str:
    # The builder stores text as HTML, with an apostrophe as &apos; (fixture S3b).
    return html.escape(text, quote=False).replace("'", "&apos;")


def _text_node(text: str, kind: str) -> dict:
    return {"type": "text", "data": {"text": _html_text(text), "type": kind},
            "config": {"size": "wide"}}


def _paragraphs(description: str) -> list[str]:
    parts = [" ".join(p.split()) for p in description.replace("\r\n", "\n").split("\n\n")]
    return [p for p in parts if p]


def build_story(trip: Trip, *, title: str | None = None, byline: str = "",
                webmap_item_id: str | None = None, include_track_webmap: bool = True,
                smooth_m: float = 0, remove_stops: bool = False, place_scale: int = 10000, photo_credit: str = "",
                seed: int | None = None, map_image: MapImage | None = None,
                allow_empty_tour: bool = False) -> StoryBuild:
    """Return the draft story, the optional track web map and the photo uploads.

    `webmap_item_id` uses an existing web map as the tour basemap. Otherwise, if
    the trip has track lines and `include_track_webmap` is true, a web map is
    generated and the draft refers to it through WEBMAP_ITEM_PLACEHOLDER, which
    `publish` replaces with the real item id.

    `allow_empty_tour` builds a tour with no places (a track to add photos to later in the builder).
    Checked by the owner 2026-12-05: the builder opens a tour with no places (story
    d4576842c83a4c2bbd3c6a0bb8102057) and lets them add one.
    """
    ids = IdFactory(seed)
    warnings: list[str] = []
    title = title or trip.title or "Trip"

    places = trip.places
    if not places and not allow_empty_tour:
        raise ValueError("the trip has no places (no GPX waypoints / GeoJSON points)")
    if len(places) > MAX_PLACES:
        raise ValueError(f"the trip has {len(places)} places; a Map Tour allows at most {MAX_PLACES}")

    nodes: dict[str, dict] = {}
    resources: dict[str, dict] = {}
    uploads: list[tuple[Path, str]] = []

    theme_id = ids.resource()
    resources[theme_id] = {"type": "story-theme", "data": {"themeId": "summit", "themeBaseVariableOverrides": {}}}

    cover_id = ids.node()
    nodes[cover_id] = {"type": "storycover", "data": {
        "type": "minimal", "title": title, "summary": "", "byline": byline,
        "titlePanelVerticalPosition": "top", "titlePanelHorizontalPosition": "start",
        "titlePanelStyle": "gradient"}}
    nav_id = ids.node()
    nodes[nav_id] = {"type": "navigation", "data": {"links": []}, "config": {"isHidden": True}}

    geometries: dict[str, dict] = {}
    tour_places: list[dict] = []
    for pl in places:
        gid = ids.geometry()
        geometries[gid] = {"id": gid, "type": "POINT_NUMBERED_TOUR",
                           "nodes": [{"long": pl.lon, "lat": pl.lat}]}
        title_id = ids.node()
        nodes[title_id] = _text_node(pl.title, "h3")
        content_ids = []
        for para in _paragraphs(pl.description):
            cid = ids.node()
            nodes[cid] = _text_node(para, "paragraph")
            content_ids.append(cid)
        place = {"id": ids.node(), "featureId": gid, "contents": content_ids, "title": title_id}

        photos = list(pl.photos)
        if len(photos) > MAX_IMAGES_PER_PLACE:
            warnings.append(f"'{pl.title}': {len(photos)} photos, only the first {MAX_IMAGES_PER_PLACE} are used")
            photos = photos[:MAX_IMAGES_PER_PLACE]
        image_nodes = []
        for ph in photos:
            ph = Path(ph)
            if not ph.is_file():
                warnings.append(f"'{pl.title}': photo not found, skipped: {ph}")
                continue
            info = read_photo_info(ph)
            suffix = ".jpeg" if ph.suffix.lower() in (".jpg", ".jpeg") else ph.suffix.lower()
            res_file = ids.resource_file(suffix)
            rid = ids.resource()
            data = {"resourceId": res_file, "provider": "item-resource"}
            if info.height and info.width:
                data["height"] = info.height
                data["width"] = info.width
            else:
                warnings.append(f"'{pl.title}': could not read the size of {ph.name}")
            resources[rid] = {"type": "image", "data": data}
            nid = ids.node()
            img = {"image": rid}
            meta = pl.photo_meta.get(ph, {})
            # Same keys as builder-made images (fixture S3b): alt is plain text,
            # attribution is HTML. An empty alt is left out, never invented.
            if str(meta.get("alt") or "").strip():
                img["alt"] = str(meta["alt"]).strip()
            credit = str(meta.get("attribution") or photo_credit or "").strip()
            if credit:
                img["attribution"] = _html_text(credit)
            nodes[nid] = {"type": "image", "data": img}
            image_nodes.append(nid)
            uploads.append((ph, res_file))
        if image_nodes:
            car_id = ids.node()
            nodes[car_id] = {"type": "carousel", "children": image_nodes}
            place["media"] = car_id
        tour_places.append(place)

    tour_map_data: dict = {"geometries": geometries, "mode": "2d", "defaultScale": place_scale}
    webmap = None
    webmap_media: list[tuple[Path, str]] = []
    basemap_item = webmap_item_id
    if map_image is not None and webmap_item_id:
        warnings.append("the map image is not used: an existing web map was given as the basemap")
        map_image = None
    found = cones(places, trip.declination, place_scale)
    if found and (webmap_item_id or not include_track_webmap):
        warnings.append("the photo directions are not drawn: they go in the web map that publishing creates")
    elif trip.declination is None and any(c["magnetic"] for c in found):
        warnings.append("photo directions are from magnetic north and could not be corrected to true north")
    if not basemap_item and include_track_webmap and (trip.lines or map_image is not None or found):
        webmap = build_track_webmap(trip, title=f"{title} — track", smooth_m=smooth_m, remove_stops=remove_stops,
                                    min_scale=place_scale, map_image=map_image)
        if map_image is not None:
            webmap_media.append((map_image.path, resource_name(map_image)))
        basemap_item = WEBMAP_ITEM_PLACEHOLDER
    elif trip.lines and not include_track_webmap and not webmap_item_id:
        warnings.append("the track is not shown: no web map was requested")
    if basemap_item:
        wm_res = ids.resource()
        resources[wm_res] = {"type": "webmap", "data": {"type": "minimal", "itemId": basemap_item,
                                                        "itemType": "Web Map"}}
        tour_map_data["basemap"] = {"type": "resource", "value": wm_res}
    tour_map_id = ids.node()
    nodes[tour_map_id] = {"type": "tour-map", "data": tour_map_data}

    tour_id = ids.node()
    nodes[tour_id] = {"type": "tour", "data": {
        "type": "guided-tour", "subtype": "map-focused", "narrativePanelPosition": "start",
        "places": tour_places, "narrativePanelSize": "small", "map": tour_map_id,
        "accentColor": "accentColor1"}}

    credits_id = ids.node()
    nodes[credits_id] = {"type": "credits", "children": []}

    root_id = ids.node()
    nodes[root_id] = {"type": "story", "data": {"storyTheme": theme_id},
                      "config": {"coverDate": "first-published"},
                      "children": [cover_id, nav_id, tour_id, credits_id]}

    draft = {"root": root_id, "nodes": nodes, "resources": resources}
    return StoryBuild(draft=draft, webmap=webmap, uploads=uploads, warnings=warnings,
                      webmap_media=webmap_media)


# --- track web map -----------------------------------------------------------

_R = 6378137.0


def _to_web_mercator(lon: float, lat: float) -> list[float]:
    lat = max(min(lat, 85.05112878), -85.05112878)
    x = math.radians(lon) * _R
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * _R
    return [round(x, 2), round(y, 2)]


def trip_extent(trip: Trip) -> tuple[float, float, float, float]:
    """(xmin, ymin, xmax, ymax) in longitude/latitude over places and lines."""
    xs = [p.lon for p in trip.places] + [x for ln in trip.lines for seg in ln.segments for x, _ in seg]
    ys = [p.lat for p in trip.places] + [y for ln in trip.lines for seg in ln.segments for _, y in seg]
    return min(xs), min(ys), max(xs), max(ys)


def initial_extent(trip: Trip, min_scale: int) -> dict:
    """Web Mercator extent around every place and line, padded 10% a side.

    Never smaller than a 1:`min_scale` view of about 800 pixels, so a single
    place or a short walk does not open zoomed in further than that.
    """
    xmin, ymin, xmax, ymax = trip_extent(trip)
    (x0, y0), (x1, y1) = _to_web_mercator(xmin, ymin), _to_web_mercator(xmax, ymax)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = (x1 - x0) * 1.2, (y1 - y0) * 1.2
    # Ground metres across 800 px at 96 dpi, in Web Mercator units (stretched by 1/cos(lat)).
    stretch = 1 / math.cos(math.radians((ymin + ymax) / 2))
    min_span = min_scale * 0.0254 / 96 * 800 * stretch
    w, h = max(w, min_span), max(h, min_span)
    return {"spatialReference": {"wkid": 102100, "latestWkid": 3857},
            "xmin": round(cx - w / 2, 2), "ymin": round(cy - h / 2, 2),
            "xmax": round(cx + w / 2, 2), "ymax": round(cy + h / 2, 2)}


def drawn_segment(line, index: int, smooth_m: float, remove_stops: bool) -> list[tuple[float, float]]:
    """Segment `index` of a line as it is to be drawn. Only recorded tracks are tidied: hand-drawn lines and areas
    stay as drawn, and the trip itself is not changed."""
    points = line.segments[index]
    if line.kind != "track":
        return points
    if remove_stops:
        points = collapse_stops(points, line.times[index] if index < len(line.times) else [])
    return smooth_line(points, smooth_m)


def build_track_webmap(trip: Trip, *, title: str, smooth_m: float = 0, remove_stops: bool = False,
                       min_scale: int = DEFAULT_PLACE_SCALE, map_image: MapImage | None = None) -> dict:
    """A web map with a topographic basemap and the trip's lines as a feature collection.

    `smooth_m` > 0 smooths each recorded track (geom.smooth_line), and `remove_stops` first takes out the wander made
    while standing still (geom.collapse_stops); places are not moved.
    """
    features = []
    for oid, ln in enumerate(trip.lines, start=1):
        features.append({
            "geometry": {"paths": [[_to_web_mercator(x, y) for x, y in drawn_segment(ln, i, smooth_m, remove_stops)]
                                   for i in range(len(ln.segments))],
                         "spatialReference": {"wkid": 102100, "latestWkid": 3857}},
            "attributes": {"OBJECTID": oid, "name": ln.name}})
    found = cones(trip.places, trip.declination, min_scale)
    xmin, ymin, xmax, ymax = trip_extent(trip) if (trip.lines or trip.places) else (0, 0, 0, 0)
    sr = {"wkid": 102100, "latestWkid": 3857}
    # Shape follows feature collections saved by Map Viewer (2026.3, web map 2.38):
    # layerType on the operational layer; id + spatialReference in layerDefinition.
    # See tests/fixtures/mapviewer-feature-collection-shape.json.
    layer = {
        "layerDefinition": {
            "id": 0, "name": "Track", "geometryType": "esriGeometryPolyline",
            "objectIdField": "OBJECTID",
            "fields": [{"name": "OBJECTID", "type": "esriFieldTypeOID", "alias": "OBJECTID"},
                       {"name": "name", "type": "esriFieldTypeString", "alias": "Name", "length": 256}],
            "spatialReference": sr,
            "drawingInfo": {"renderer": {"type": "simple", "symbol": {
                "type": "esriSLS", "style": "esriSLSSolid", "color": [214, 40, 40, 255], "width": 3}}},
        },
        "featureSet": {"geometryType": "esriGeometryPolyline", "features": features},
    }
    return {
        "title": title,
        "extent_lonlat": [xmin, ymin, xmax, ymax],
        "data": {
            # The first layer is the bottom one: the field map under the track.
            "operationalLayers": ([media_layer(map_image, resource_name(map_image), "Field map")]
                                  if map_image is not None else []) + ([cone_layer(found)] if found else []) + [
                {"id": "track", "title": "Track", "layerType": "ArcGISFeatureLayer",
                 "visibility": True, "opacity": 1, "featureCollection": {"layers": [layer]}}],
            "baseMap": {"title": "Topographic", "baseMapLayers": [{
                "id": "World_Topo_Map", "title": "World Topographic Map", "layerType": "ArcGISTiledMapServiceLayer",
                "url": "https://services.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer",
                "visibility": True, "opacity": 1}]},
            "spatialReference": sr,
            # Same form as the builder-made web map in the S1b fixture.
            "initialState": {"viewpoint": {"targetGeometry": initial_extent(trip, min_scale)}},
            "authoringApp": "map-tour-mobile",
            "authoringAppVersion": "0.5",
            "version": "2.38",
        },
    }
