"""A view cone for each photo that records which way the camera faced.

The names follow ArcGIS Oriented Imagery (CameraHeading, HorizontalFieldOfView,
NearDistance, FarDistance; heading in degrees clockwise from north), so the same
facts could later feed an Oriented Imagery dataset. No Oriented Imagery code is
used: the cone is a circular sector on the ground.
"""

from __future__ import annotations

import math

from .exif import read_photo_info

DEFAULT_FIELD_OF_VIEW = 60.0
# How long a cone is on screen at the zoom a tour place opens at: long enough to show past the place's marker.
CONE_PIXELS = 50
_STEP_DEG = 5.0
_FRAME_DIAGONAL_MM = 43.27  # of 36 x 24 mm film, which "35 mm equivalent" focal lengths refer to
_R = 6378137.0


def field_of_view(info) -> float:
    """Horizontal field of view in degrees from the 35 mm focal length, or the default without one."""
    if not info.focal_35mm or not info.width or not info.height:
        return DEFAULT_FIELD_OF_VIEW
    across = _FRAME_DIAGONAL_MM * info.width / math.hypot(info.width, info.height)
    return round(math.degrees(2 * math.atan(across / (2 * info.focal_35mm))), 1)


def far_distance(lat: float, place_scale: int) -> float:
    """Ground metres that CONE_PIXELS cover at latitude `lat` on a map at 1:`place_scale` (96 dpi)."""
    return round(CONE_PIXELS * place_scale * 0.0254 / 96 * math.cos(math.radians(lat)), 1)


def cones(places, declination: float | None, place_scale: int) -> list[dict]:
    """One entry per photo with a direction. `declination` (degrees east) turns magnetic directions into true ones."""
    out = []
    for place in places:
        for photo in place.photos:
            info = read_photo_info(photo)
            if info.direction is None:
                continue
            heading = info.direction
            if not info.direction_is_true and declination is not None:
                heading += declination
            out.append({"title": place.title, "lon": place.lon, "lat": place.lat, "heading": round(heading % 360, 1),
                        "fov": field_of_view(info), "far": far_distance(place.lat, place_scale),
                        "magnetic": not info.direction_is_true})
    return out


def _mercator(lon: float, lat: float) -> tuple[float, float]:
    return math.radians(lon) * _R, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * _R


def ring(cone: dict) -> list[list[float]]:
    """The sector in Web Mercator: camera, arc from left to right, camera (clockwise, as Esri outer rings are)."""
    x, y = _mercator(cone["lon"], cone["lat"])
    # Web Mercator units are stretched by 1/cos(latitude) against ground metres.
    radius = cone["far"] / math.cos(math.radians(cone["lat"]))
    steps = max(1, math.ceil(cone["fov"] / _STEP_DEG))
    arc = []
    for k in range(steps + 1):
        bearing = math.radians(cone["heading"] - cone["fov"] / 2 + cone["fov"] * k / steps)
        arc.append([round(x + radius * math.sin(bearing), 2), round(y + radius * math.cos(bearing), 2)])
    apex = [round(x, 2), round(y, 2)]
    return [apex, *arc, apex]


def cone_layer(found: list[dict]) -> dict:
    """The web map's operational layer for the cones."""
    sr = {"wkid": 102100, "latestWkid": 3857}
    fields = [{"name": "OBJECTID", "type": "esriFieldTypeOID", "alias": "OBJECTID"},
              {"name": "name", "type": "esriFieldTypeString", "alias": "Name", "length": 256},
              {"name": "CameraHeading", "type": "esriFieldTypeDouble", "alias": "Camera heading"},
              {"name": "HorizontalFieldOfView", "type": "esriFieldTypeDouble", "alias": "Horizontal field of view"},
              {"name": "NearDistance", "type": "esriFieldTypeDouble", "alias": "Near distance"},
              {"name": "FarDistance", "type": "esriFieldTypeDouble", "alias": "Far distance"}]
    features = [{"geometry": {"rings": [ring(c)], "spatialReference": sr},
                 "attributes": {"OBJECTID": i, "name": c["title"], "CameraHeading": c["heading"],
                                "HorizontalFieldOfView": c["fov"], "NearDistance": 0, "FarDistance": c["far"]}}
                for i, c in enumerate(found, start=1)]
    # The hue of the app's location dot (#1E88E5), lighter: #64B5F6 filled, #42A5F5 around.
    symbol = {"type": "esriSFS", "style": "esriSFSSolid", "color": [100, 181, 246, 115],
              "outline": {"type": "esriSLS", "style": "esriSLSSolid", "color": [66, 165, 245, 255], "width": 1}}
    return {"id": "photo-direction", "title": "Photo direction", "layerType": "ArcGISFeatureLayer",
            "visibility": True, "opacity": 1, "featureCollection": {"layers": [{
                "layerDefinition": {"id": 0, "name": "Photo direction", "geometryType": "esriGeometryPolygon",
                                    "objectIdField": "OBJECTID", "fields": fields, "spatialReference": sr,
                                    "drawingInfo": {"renderer": {"type": "simple", "symbol": symbol}}},
                "featureSet": {"geometryType": "esriGeometryPolygon", "features": features}}]}}
