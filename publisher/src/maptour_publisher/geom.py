"""Small geometry helpers on longitude/latitude lines, in metres.

`smooth_line` softens GPS jitter in a drawn track. It is a Gaussian kernel
average along the line: each point becomes the weighted mean of nearby points,
measured along the track. It is not ArcGIS Pro's Smooth Line (PAEK) algorithm,
but its `tolerance_m` is scaled so the same number gives a similar result: the
kernel reaches PAEK_SCALE × tolerance along the track. End points stay put.

Calibration (one track, 2026-12-03): on the owner's Chamberlain Creek Falls
Loop GPX, tolerance 30 m came within 0.2 m on average (2.0 m at most) of the
owner's ArcGIS Pro PAEK 30 m line, and 2,293 m long against Pro's 2,284 m.
One track is a thin basis; other tracks may differ more.
"""

from __future__ import annotations

import math

_R = 6378137.0


def _project(points: list[tuple[float, float]]) -> tuple[list[tuple[float, float]], float]:
    """Local equirectangular metres around the line's mean latitude; returns (xy, cos(lat0))."""
    lat0 = math.radians(sum(lat for _, lat in points) / len(points))
    c = math.cos(lat0)
    return [(_R * math.radians(lon) * c, _R * math.radians(lat)) for lon, lat in points], c


def _unproject(xy: list[tuple[float, float]], c: float) -> list[tuple[float, float]]:
    return [(math.degrees(x / (_R * c)), math.degrees(y / _R)) for x, y in xy]


def line_length_m(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    xy, _ = _project(points)
    return sum(math.dist(a, b) for a, b in zip(xy, xy[1:]))


PAEK_SCALE = 0.6


def smooth_line(points: list[tuple[float, float]], tolerance_m: float) -> list[tuple[float, float]]:
    """Smoothed copy of a (lon, lat) line; `tolerance_m` is meant like PAEK's tolerance."""
    if tolerance_m <= 0 or len(points) < 3:
        return list(points)
    tolerance_m = tolerance_m * PAEK_SCALE  # along-track reach of the kernel
    xy, c = _project(points)

    # Densify so the kernel has points to average even where GPS fixes are sparse.
    step = tolerance_m / 4
    dense: list[tuple[float, float]] = [xy[0]]
    for a, b in zip(xy, xy[1:]):
        d = math.dist(a, b)
        n = max(1, math.ceil(d / step))
        for k in range(1, n + 1):
            f = k / n
            dense.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))

    s = [0.0]
    for a, b in zip(dense, dense[1:]):
        s.append(s[-1] + math.dist(a, b))

    sigma = tolerance_m / 3
    out = [dense[0]]
    lo = 0
    n = len(dense)
    for i in range(1, n - 1):
        while s[lo] < s[i] - tolerance_m:
            lo += 1
        sx = sy = sw = 0.0
        j = lo
        while j < n and s[j] <= s[i] + tolerance_m:
            w = math.exp(-0.5 * ((s[j] - s[i]) / sigma) ** 2)
            sx += w * dense[j][0]
            sy += w * dense[j][1]
            sw += w
            j += 1
        out.append((sx / sw, sy / sw))
    out.append(dense[-1])

    # Thin back out: keep roughly one point per `step` metres of smoothed line.
    thinned = [out[0]]
    acc = 0.0
    for a, b in zip(out, out[1:-1]):
        acc += math.dist(a, b)
        if acc >= step:
            thinned.append(b)
            acc = 0.0
    thinned.append(out[-1])
    result = _unproject(thinned, c)
    result[0], result[-1] = points[0], points[-1]  # exact end points, no projection round-off
    return result


STOP_RADIUS_M = 15.0
STOP_SECONDS = 45.0


def collapse_stops(points: list[tuple[float, float]], times: list, radius_m: float = STOP_RADIUS_M,
                   seconds: float = STOP_SECONDS) -> list[tuple[float, float]]:
    """A copy of a recorded (lon, lat) line without the wander made while standing still.

    Where the recording stayed within `radius_m` of one of its points for at least `seconds`, those points become
    one, their average. `times` holds each point's time (or None); without matching times nothing changes. The first
    and last points never move.
    """
    n = len(points)
    if n < 3 or len(times) != n:
        return list(points)
    xy, _ = _project(points)
    out: list[tuple[float, float]] = []
    i = 0
    while i < n:
        j = i
        if times[i] is not None:
            while j + 1 < n and times[j + 1] is not None and math.dist(xy[i], xy[j + 1]) <= radius_m:
                j += 1
        if j > i and (times[j] - times[i]).total_seconds() >= seconds:
            if i == 0 or j == n - 1:
                out += ([points[0]] if i == 0 else []) + ([points[-1]] if j == n - 1 else [])
            else:
                run = points[i:j + 1]
                out.append((sum(p[0] for p in run) / len(run), sum(p[1] for p in run) / len(run)))
            i = j + 1
        else:
            out.append(points[i])
            i += 1
    return out
