"""Test helpers: a Geo Trail Maps-style GPX and minimal JPEGs with EXIF."""

from __future__ import annotations

import struct
from pathlib import Path

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "s1-guided-tour-2026-12-03"

# Same layout FeatureExport.gpx() writes (app/src/main/java/org/geotrailmaps/data/FeatureExport.kt).
GTM_GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Geo Trail Maps" xmlns="http://www.topografix.com/GPX/1/1">
<metadata><name>Seaport walk</name></metadata>
<wpt lat="32.7106406" lon="-117.1699545">
<time>2026-12-03T18:00:00Z</time>
<name>The Headquarters &amp; Seaport Village</name>
<desc>San Diego Restaurant

Second paragraph &lt;b&gt;not bold&lt;/b&gt;</desc>
</wpt>
<wpt lat="32.7090" lon="-117.1710">
<time>2026-12-03T18:30:00Z</time>
<name>A location without an image</name>
</wpt>
<trk><name>Track 1</name>
<trkseg>
<trkpt lat="32.7110" lon="-117.1690"><ele>5.0</ele><time>2026-12-03T17:55:00Z</time></trkpt>
<trkpt lat="32.7106" lon="-117.1699"><ele>5.0</ele><time>2026-12-03T18:00:00Z</time></trkpt>
<trkpt lat="32.7090" lon="-117.1710"><ele>4.0</ele><time>2026-12-03T18:30:00Z</time></trkpt>
</trkseg>
<trkseg>
<trkpt lat="32.7080" lon="-117.1720"/>
<trkpt lat="32.7075" lon="-117.1725"/>
</trkseg>
</trk>
</gpx>
"""


def _ifd(entries: list[tuple[int, int, int, bytes]], offset: int) -> tuple[bytes, bytes]:
    """Big-endian IFD at `offset`; returns (ifd bytes, overflow data placed right after it)."""
    head = struct.pack(">H", len(entries))
    data_start = offset + 2 + 12 * len(entries) + 4
    body = b""
    extra = b""
    for tag, typ, count, value in entries:
        if len(value) <= 4:
            body += struct.pack(">HHI", tag, typ, count) + value.ljust(4, b"\x00")
        else:
            body += struct.pack(">HHI", tag, typ, count) + struct.pack(">I", data_start + len(extra))
            extra += value
            if len(extra) % 2:
                extra += b"\x00"
    return head + body + struct.pack(">I", 0), extra


def _rational(*vals: tuple[int, int]) -> bytes:
    return b"".join(struct.pack(">II", n, d) for n, d in vals)


def make_jpeg(path: Path, *, width: int = 40, height: int = 30, taken: str | None = None,
              offset: str | None = None, gps: tuple[float, float] | None = None, orientation: int = 1,
              direction: tuple[float, str] | None = None, focal35: int | None = None) -> Path:
    """Write a tiny (not decodable) JPEG: SOI, APP1 EXIF, SOF0 with the size, EOI."""
    ifd0_off = 8
    n0 = 1 + (1 if taken or offset or focal35 else 0) + (1 if gps or direction else 0)
    ifd0_len = 2 + 12 * n0 + 4
    exif_off = ifd0_off + ifd0_len
    exif_entries = []
    if taken:
        exif_entries.append((0x9003, 2, 20, taken.encode() + b"\x00"))
    if offset:
        exif_entries.append((0x9011, 2, 7, offset.encode() + b"\x00"))
    if focal35:
        exif_entries.append((0xA405, 3, 1, struct.pack(">H", focal35)))
    exif_bytes, exif_extra = _ifd(exif_entries, exif_off) if exif_entries else (b"", b"")
    gps_off = exif_off + len(exif_bytes) + len(exif_extra)
    gps_bytes = gps_extra = b""
    gps_entries = []
    if gps:
        lat, lon = gps

        def dms(v: float) -> bytes:
            v = abs(v)
            d = int(v)
            m = int((v - d) * 60)
            s = round(((v - d) * 60 - m) * 60 * 100)
            return _rational((d, 1), (m, 1), (s, 100))
        gps_entries += [
            (1, 2, 2, (b"N" if lat >= 0 else b"S") + b"\x00"),
            (2, 5, 3, dms(lat)),
            (3, 2, 2, (b"E" if lon >= 0 else b"W") + b"\x00"),
            (4, 5, 3, dms(lon)),
        ]
    if direction:
        value, ref = direction
        gps_entries += [(16, 2, 2, ref.encode() + b"\x00"), (17, 5, 1, _rational((round(value * 100), 100)))]
    if gps_entries:
        gps_bytes, gps_extra = _ifd(gps_entries, gps_off)
    entries0 = [(0x0112, 3, 1, struct.pack(">H", orientation))]
    if exif_entries:
        entries0.append((0x8769, 4, 1, struct.pack(">I", exif_off)))
    if gps_entries:
        entries0.append((0x8825, 4, 1, struct.pack(">I", gps_off)))
    ifd0, ifd0_extra = _ifd(entries0, ifd0_off)
    assert not ifd0_extra
    tiff = b"MM" + struct.pack(">HI", 42, ifd0_off) + ifd0 + exif_bytes + exif_extra + gps_bytes + gps_extra
    app1 = b"Exif\x00\x00" + tiff
    sof = b"\x08" + struct.pack(">HH", height, width) + b"\x03" + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    jpeg = (b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1
            + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9")
    Path(path).write_bytes(jpeg)
    return Path(path)
