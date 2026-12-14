"""Read the few photo facts the publisher needs, using only the standard library.

For JPEG: pixel size (corrected for the EXIF orientation), the time the photo
was taken (DateTimeOriginal plus OffsetTimeOriginal when present), the GPS
position, the direction the camera faced and its 35 mm focal length. For PNG: pixel size only.

This is a deliberately small reader, not a general EXIF library. Anything it
cannot read comes back as None; it never raises on a malformed file.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

# JPEG start-of-frame markers that carry the image size (not DHT/JPG/DAC).
_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}

_TAG_ORIENTATION = 0x0112
_TAG_EXIF_IFD = 0x8769
_TAG_GPS_IFD = 0x8825
_TAG_DATETIME_ORIGINAL = 0x9003
_TAG_OFFSET_TIME_ORIGINAL = 0x9011
_TAG_FOCAL_35MM = 0xA405

_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


@dataclass
class PhotoInfo:
    width: int | None = None
    height: int | None = None
    # Naive local time as the camera wrote it, plus the offset if the camera wrote one.
    taken_local: datetime | None = None
    taken_offset: timedelta | None = None
    lat: float | None = None
    lon: float | None = None
    # Degrees clockwise from north; magnetic north unless direction_is_true.
    direction: float | None = None
    direction_is_true: bool = False
    focal_35mm: int | None = None

    def taken_utc(self, assumed_tz) -> datetime | None:
        """The capture instant. `assumed_tz` is a tzinfo used only when the photo has no offset."""
        if self.taken_local is None:
            return None
        if self.taken_offset is not None:
            return self.taken_local.replace(tzinfo=timezone(self.taken_offset)).astimezone(timezone.utc)
        return self.taken_local.replace(tzinfo=assumed_tz).astimezone(timezone.utc)


def read_photo_info(path: Path) -> PhotoInfo:
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return PhotoInfo(width=w, height=h)
    if data[:2] == b"\xff\xd8":
        try:
            return _read_jpeg(data)
        except (struct.error, IndexError, ValueError):
            return PhotoInfo()
    return PhotoInfo()


def _read_jpeg(data: bytes) -> PhotoInfo:
    info = PhotoInfo()
    orientation = 1
    i = 2
    n = len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker == 0xD9 or marker == 0xDA:  # end of image / start of scan: no more headers
            break
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i + 4:i + 2 + seg_len]
        if marker == 0xE1 and seg[:6] == b"Exif\x00\x00":
            orientation = _read_exif(seg[6:], info)
        elif marker in _SOF_MARKERS and len(seg) >= 5:
            info.height, info.width = struct.unpack(">HH", seg[1:5])
        i += 2 + seg_len
    if orientation in (5, 6, 7, 8) and info.width and info.height:
        info.width, info.height = info.height, info.width
    return info


def _read_exif(tiff: bytes, info: PhotoInfo) -> int:
    """Fill `info` from a TIFF-structured EXIF block; return the orientation tag (1 if absent)."""
    if tiff[:2] == b"II":
        e = "<"
    elif tiff[:2] == b"MM":
        e = ">"
    else:
        return 1
    if struct.unpack(e + "H", tiff[2:4])[0] != 42:
        return 1

    def ifd(offset: int) -> dict[int, object]:
        out: dict[int, object] = {}
        if offset <= 0 or offset + 2 > len(tiff):
            return out
        count = struct.unpack(e + "H", tiff[offset:offset + 2])[0]
        for k in range(count):
            p = offset + 2 + 12 * k
            if p + 12 > len(tiff):
                break
            tag, typ, num = struct.unpack(e + "HHI", tiff[p:p + 8])
            size = _TYPE_SIZES.get(typ, 0) * num
            if size == 0:
                continue
            if size <= 4:
                raw = tiff[p + 8:p + 8 + size]
            else:
                vo = struct.unpack(e + "I", tiff[p + 8:p + 12])[0]
                raw = tiff[vo:vo + size]
                if len(raw) < size:
                    continue
            out[tag] = _decode(e, typ, num, raw)
        return out

    first_offset = struct.unpack(e + "I", tiff[4:8])[0]
    ifd0 = ifd(first_offset)
    orientation = _first_int(ifd0.get(_TAG_ORIENTATION)) or 1

    exif_off = _first_int(ifd0.get(_TAG_EXIF_IFD))
    if exif_off:
        sub = ifd(exif_off)
        info.taken_local = _parse_exif_datetime(sub.get(_TAG_DATETIME_ORIGINAL))
        info.taken_offset = _parse_offset(sub.get(_TAG_OFFSET_TIME_ORIGINAL))
        info.focal_35mm = _first_int(sub.get(_TAG_FOCAL_35MM)) or None

    gps_off = _first_int(ifd0.get(_TAG_GPS_IFD))
    if gps_off:
        g = ifd(gps_off)
        lat = _dms(g.get(2))
        lon = _dms(g.get(4))
        if lat is not None and lon is not None:
            if str(g.get(1, "N")).upper().startswith("S"):
                lat = -lat
            if str(g.get(3, "E")).upper().startswith("W"):
                lon = -lon
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                info.lat, info.lon = lat, lon
        direction = g.get(17)  # GPSImgDirection; 16 is its reference, "T" true or "M" magnetic
        if isinstance(direction, list) and direction and direction[0] is not None and 0 <= direction[0] <= 360:
            info.direction = float(direction[0])
            info.direction_is_true = str(g.get(16, "")).upper().startswith("T")
    return orientation


def _decode(e: str, typ: int, num: int, raw: bytes):
    if typ == 2:  # ASCII
        return raw.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    if typ == 3:
        return list(struct.unpack(e + "H" * num, raw))
    if typ in (4, 9):
        return list(struct.unpack(e + ("I" if typ == 4 else "i") * num, raw))
    if typ in (5, 10):
        vals = struct.unpack(e + ("I" if typ == 5 else "i") * (2 * num), raw)
        return [(vals[2 * k] / vals[2 * k + 1]) if vals[2 * k + 1] else None for k in range(num)]
    return raw


def _first_int(v) -> int | None:
    if isinstance(v, list) and v and isinstance(v[0], int):
        return v[0]
    return None


def _dms(v) -> float | None:
    if not isinstance(v, list) or len(v) != 3 or any(x is None for x in v):
        return None
    return v[0] + v[1] / 60 + v[2] / 3600


def _parse_exif_datetime(v) -> datetime | None:
    if not isinstance(v, str):
        return None
    try:
        return datetime.strptime(v[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def _parse_offset(v) -> timedelta | None:
    if not isinstance(v, str) or len(v) < 6 or v[0] not in "+-" or v[3] != ":":
        return None
    try:
        sign = -1 if v[0] == "-" else 1
        return sign * timedelta(hours=int(v[1:3]), minutes=int(v[4:6]))
    except ValueError:
        return None
