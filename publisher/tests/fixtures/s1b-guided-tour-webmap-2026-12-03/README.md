# S1b fixture: the same test tour with a web map basemap (2026-12-03)

The S1 story (`e47625fe3aa44c9dbcd587c2020f52f9`) after the owner added a web
map basemap in the builder and republished it. Captured with `curl`, without
signing in, at about 20:00 PT on 2026-12-03. **Do not edit these files.**

| File | Source |
|---|---|
| `item.json`, `data.json`, `resources.json`, `resources/published_data.json` | the story, captured the same way as `../s1-guided-tour-2026-12-03/` |
| `webmap/item.json`, `webmap/data.json` | web map `8829db8eaad34345b4403b074f14c24d` ("Map Tour Mobile test map", public) |

Photos are not committed. `SHA256SUMS` was written at capture time.

## What it settles

- **How a tour refers to its basemap web map.** The `tour-map` node's data
  gains `"mode": "2d"` and `"basemap": {"type": "resource", "value": "r-…"}`.
  That resource is
  `{"type": "webmap", "data": {"type": "minimal", "itemType": "Web Map", "itemId": "<id>"}}`.
  This matches what the publisher took from the Classic Converter app; this
  capture confirms it.
- `data.json` and `published_data.json` were again byte-identical.

## How the owner made the web map

ArcGIS Online no longer imports a GPX file directly. The owner converted the
Geo Trail Maps GPX to a feature class in ArcGIS Pro, smoothed it with the
Smooth Line tool (PAEK, 30 m), and published it as a hosted feature layer
(`c50a36ee29d74cd6a50a7b887ac296ee`). The web map was saved by Map Viewer
(`authoringAppVersion` 2026.3, web map `version` 2.38). Publishing a hosted
layer needs the publish privilege. The publisher instead writes the track
straight into the web map as a feature collection, which needs only the
create-content privilege; that path is still UNVERIFIED in ArcGIS Online.
