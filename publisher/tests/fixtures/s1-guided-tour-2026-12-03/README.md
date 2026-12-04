# S1 fixture: hand-built guided Map Tour (2026-12-03)

These files are raw captures of the story the owner built in the ArcGIS
StoryMaps builder for spike S1 (`docs/decisions/ADR-002-architecture.md`,
decision 4). They are the reference the publisher's `maptour` command is tested
against. **Do not edit them.** To refresh them, capture a new dated folder.

| | |
|---|---|
| Story | "Map Tour Mobile test", `e47625fe3aa44c9dbcd587c2020f52f9` |
| URL | <https://storymaps.arcgis.com/stories/e47625fe3aa44c9dbcd587c2020f52f9> |
| Owner / sharing | `dasbury_storymaps`, public |
| Builder version | `smversionpublished:26.47.1423` (item `typeKeywords`) |
| Captured | 2026-12-03, about 18:12 PT, unauthenticated, with `curl` |

## Files

| File | Source (`https://www.arcgis.com/sharing/rest/content/items/<id>…`) |
|---|---|
| `item.json` | `?f=json` — item properties |
| `data.json` | `/data?f=json` — the story document |
| `resources.json` | `/resources?f=json&num=100` — the resource list an anonymous reader sees |
| `resources/published_data.json` | `/resources/published_data.json` |
| `resources/oembed.json`, `resources/oembed.xml` | `/resources/oembed.*` |

`SHA256SUMS` was written with `sha256sum` at capture time. Check it with
`sha256sum -c SHA256SUMS` from this folder.

**Not committed:** the place-1 photo, `981CMh3xjAXrT_PCLpGcm.jpeg` (JPEG,
700×500, 176,839 bytes, SHA-256
`3116c6944313767afcb2a196388f218fe33e6c7e63585f6651ffdbd56ad198d6`). Its
copyright is unknown and this repo is public. Tests that need an image use a
generated placeholder.

## What the capture shows

These are observations from this one story, not Esri documentation.

- **Draft and published copies.** `data.json` and `published_data.json` were
  byte-identical at capture time (same SHA-256).
- **A hidden draft resource.** `typeKeywords` names a draft resource,
  `smdraftresourceid:draft_1796348462042.json`, that the anonymous resource
  list does not include. It is probably visible only to the owner; this is
  UNCONFIRMED.
- **Status keywords.** `typeKeywords` also carries `smstatuspublished`,
  `smpublisheddate:…`, `smfirstpublisheddate:…`, `smguidedtour` and
  `smversiondraft:…`/`smversionpublished:…`. A generated story will probably
  need the same set. The capture does not show whether the builder requires
  them.
- **Document shape.** The document is a flat node graph: `root` → a `story`
  node, whose `children` are `storycover`, `navigation`, `tour` and `credits`.
  - Text, images and carousels are separate nodes, referenced by ID.
  - Shared objects (the image, the story theme) live under `resources` and are
    referenced as `r-…` IDs.
- **The `tour` node** has data `type: guided-tour`, `subtype: map-focused`,
  `map: <tour-map node>` and `places[]`. Each place has:
  - `id`;
  - `featureId`, a UUID that keys into the tour-map's `geometries`;
  - `title`, the ID of an `h3` text node;
  - `contents[]`, the IDs of paragraph text nodes;
  - optional `media`, the ID of a `carousel` node whose children are `image`
    nodes. The text-only place has no `media` key at all.
- **The `tour-map` node** holds `geometries`, keyed by UUID. Each is
  `{id, type: "POINT_NUMBERED_TOUR", nodes: [{long, lat}], scale?}` in
  longitude/latitude (WGS84). Only place 1 has a `scale`.
- **No basemap or web map is referenced anywhere.** The tour uses the default
  basemap. A tour with a web map basemap was not captured, so how one is
  referenced is still unknown.
- **Images** are `resources.r-….data = {resourceId, provider: "item-resource",
  height, width}`. The file is stored as an item resource of the story.
- **Item description and thumbnail.** The item `description` was set from
  place 1's paragraph text. The item thumbnail property points at the place-1
  image.
- **oEmbed files.** `oembed.json` and `oembed.xml` are resources written at
  publish time.

## Still open

- A capture with a web map basemap: how a tour refers to its web map.
- A data-driven tour, if the account can publish hosted feature layers.
- The owner-only draft resource, which needs an authenticated read.
