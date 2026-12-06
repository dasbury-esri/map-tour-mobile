"""The field map as a picture, for a media layer in the tour's web map.

A web map's media layer (layerType "MediaLayer") holds a JPEG or PNG stored as a web map
resource, placed by a projective transform from image pixels to Web Mercator metres. The shape
follows a media layer saved by Map Viewer (2026-12-05; tests/fixtures/mapviewer-media-layer-2026-12-05/):
- pixels: x right, y down, origin at the image's upper-left corner;
- `georeference.coefficients` = [a, b, c, d, e, f, g, h], with
  X = (a x + b y + c) / (g x + h y + 1) and Y = (d x + e y + f) / (g x + h y + 1);
- `controlPoints` = the four corner handles in pixels, ordered lower-left, upper-left,
  upper-right, lower-right (Map Viewer insets them 5% from the image edge; here they are the corners).
The picture and its corners come from the app (it renders the map's PDF) or from a world file.
"""

from __future__ import annotations

import math
import struct
import uuid
from dataclasses import dataclass
from pathlib import Path

_R = 6378137.0
_NS = uuid.UUID("5c0b2a3e-8f61-4b7a-9d52-0a1e6c3f7b94")
MAX_PIXELS = 60_000_000  # a guard on decompression cost for the viewer, not a published limit


class MapImageError(ValueError):
    pass


@dataclass
class MapImage:
    path: Path
    width: int
    height: int
    # lon, lat of the image's four corners, WGS84 (NAD83 within about a metre)
    nw: tuple[float, float]
    ne: tuple[float, float]
    se: tuple[float, float]
    sw: tuple[float, float]

    @property
    def mime(self) -> str:
        return "image/png" if self.path.suffix.lower() == ".png" else "image/jpeg"


def web_mercator(lon: float, lat: float) -> tuple[float, float]:
    lat = max(min(lat, 85.05112878), -85.05112878)
    return (math.radians(lon) * _R, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * _R)


def _solve8(rows: list[list[float]], rhs: list[float]) -> list[float]:
    n = 8
    m = [r + [v] for r, v in zip(rows, rhs)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise MapImageError("the four corners do not define a placement (they are in a line)")
        m[col], m[piv] = m[piv], m[col]
        for r in range(n):
            if r != col:
                k = m[r][col] / m[col][col]
                m[r] = [a - k * b for a, b in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] for i in range(n)]


def fit_projective(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> list[float]:
    """The 8 coefficients [a..h] of the projective map src -> dst, from four point pairs.

    Pixels run to thousands and Web Mercator metres to ten million, so the system is solved on
    coordinates scaled to about 0..1 and the result converted back; solved raw, it loses about five digits.
    """
    sx = max(abs(x) for x, _ in src) or 1.0
    sy = max(abs(y) for _, y in src) or 1.0
    x0, y0 = dst[0]
    big_x = max(abs(X - x0) for X, _ in dst) or 1.0
    big_y = max(abs(Y - y0) for _, Y in dst) or 1.0
    rows, rhs = [], []
    for (px, py), (X, Y) in zip(src, dst):
        x, y, u, v = px / sx, py / sy, (X - x0) / big_x, (Y - y0) / big_y
        rows.append([x, y, 1, 0, 0, 0, -x * u, -y * u])
        rhs.append(u)
        rows.append([0, 0, 0, x, y, 1, -x * v, -y * v])
        rhs.append(v)
    a, b, c, d, e, f, g, h = _solve8(rows, rhs)
    return [x0 * g / sx + big_x * a / sx, x0 * h / sy + big_x * b / sy, x0 + big_x * c,
            y0 * g / sx + big_y * d / sx, y0 * h / sy + big_y * e / sy, y0 + big_y * f,
            g / sx, h / sy]


def apply_projective(c: list[float], x: float, y: float) -> tuple[float, float]:
    w = c[6] * x + c[7] * y + 1
    return ((c[0] * x + c[1] * y + c[2]) / w, (c[3] * x + c[4] * y + c[5]) / w)


def georeference(img: MapImage) -> dict:
    w, h = img.width, img.height
    pixels = [(0, h), (0, 0), (w, 0), (w, h)]  # lower-left, upper-left, upper-right, lower-right
    corners = [img.sw, img.nw, img.ne, img.se]
    coefficients = fit_projective(pixels, [web_mercator(lon, lat) for lon, lat in corners])
    return {"controlPoints": [{"x": x, "y": y} for x, y in pixels],
            "spatialReference": {"latestWkid": 3857, "wkid": 102100},
            "coefficients": coefficients, "height": h, "width": w}


def resource_name(img: MapImage) -> str:
    """A stable file name for the web map resource, like Map Viewer's <uuid>.jpeg."""
    digest = uuid.uuid5(_NS, f"{img.path.stat().st_size}|{img.width}x{img.height}|{img.nw}|{img.se}")
    return f"{digest}.{'png' if img.mime == 'image/png' else 'jpeg'}"


def media_layer(img: MapImage, name: str, title: str) -> dict:
    return {"id": "map-image", "layerType": "MediaLayer", "title": title, "mediaType": "image",
            "url": f"./resources/media/{name}", "visibility": True, "opacity": 1,
            "georeference": georeference(img)}


def image_size(path: Path) -> tuple[int, int]:
    """Pixel size of a JPEG or PNG, read from its header."""
    with open(path, "rb") as f:
        head = f.read(26)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            return struct.unpack(">II", head[16:24])
        if head[:2] != b"\xff\xd8":
            raise MapImageError(f"{path.name}: not a JPEG or PNG (media layers take only those)")
        f.seek(2)
        while True:
            b = f.read(1)
            while b and b != b"\xff":
                b = f.read(1)
            while b == b"\xff":
                b = f.read(1)
            if not b:
                raise MapImageError(f"{path.name}: no image size found")
            marker = b[0]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            seg = f.read(2)
            if len(seg) < 2:
                raise MapImageError(f"{path.name}: truncated JPEG")
            length = struct.unpack(">H", seg)[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                data = f.read(5)
                height, width = struct.unpack(">HH", data[1:5])
                return width, height
            f.seek(length - 2, 1)


def from_world_file(path: Path) -> MapImage:
    """An image with a world file beside it (.wld, or .jgw/.pgw), in geographic degrees (WGS84/NAD83)."""
    path = Path(path)
    world = next((path.with_suffix(s) for s in (".wld", ".jgw", ".jpgw", ".pgw", ".pngw")
                  if path.with_suffix(s).is_file()), None)
    if world is None:
        raise MapImageError(f"{path.name}: no world file (.wld, .jgw or .pgw) beside it to say where it is")
    try:
        a, d, b, e, c, f = (float(v) for v in world.read_text().split()[:6])
    except ValueError as err:
        raise MapImageError(f"{world.name}: not a world file") from err
    if abs(b) > 1e-12 or abs(d) > 1e-12:
        raise MapImageError(f"{world.name}: a rotated world file isn't supported")
    if abs(c) > 180 or abs(f) > 90:
        raise MapImageError(f"{world.name}: coordinates are not degrees of longitude and latitude; "
                            f"warp the image to WGS84 or NAD83 first (gdalwarp -t_srs EPSG:4326)")
    w, h = image_size(path)
    west, north = c - a / 2, f - e / 2  # a world file gives the centre of the upper-left pixel
    east, south = west + a * w, north + e * h
    return MapImage(path, w, h, nw=(west, north), ne=(east, north), se=(east, south), sw=(west, south))


def check(img: MapImage) -> None:
    if img.path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        raise MapImageError(f"{img.path.name}: a media layer takes only a JPEG or PNG")
    if img.width * img.height > MAX_PIXELS:
        raise MapImageError(f"{img.path.name}: {img.width}x{img.height} px is too large; resize it (about 6,000 px a side at most)")
    for name, (lon, lat) in (("nw", img.nw), ("ne", img.ne), ("se", img.se), ("sw", img.sw)):
        if not (-180 <= lon <= 180 and -90 < lat < 90):
            raise MapImageError(f"{name} corner {lon}, {lat} is not a longitude and latitude")
