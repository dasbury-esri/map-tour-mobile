# PAEK reference (2026-12-03)

An independent reference for `--smooth-track`, which is the publisher's own
smoothing.

| File | What it is |
|---|---|
| `chamberlain-creek-falls-loop.gpx` | The owner's Geo Trail Maps export: 432 timed track points, no waypoints. Copied from `publisher/Chamberlain Creek Falls Loop.gpx`. |
| `pro-paek30-track.json` | The same track after the owner ran it through ArcGIS Pro: GPX → feature class → Smooth Line, PAEK, 30 m tolerance. Queried with `curl` from the public hosted layer `ChamberlainCrFallsLoop` (item `c50a36ee29d74cd6a50a7b887ac296ee`), `outSR=4326`, without signing in. |

`tests/test_publisher.py` (`PaekReference`) checks that `smooth_line(…, 30)`
stays close to Pro's line. This is one track; it calibrates the tolerance scale
but does not prove the two methods agree on every track.
