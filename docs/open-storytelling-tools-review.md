# Open storytelling tools: can a `.trip.zip` feed them?

Reviewed 2026-12-07 by reading each project's README, licence text and source on GitHub. **Nothing here was loaded in
a viewer or run**, so "fits" means "the format has a place for it", not "seen working". Activity dates are the last
push GitHub reported that day.

## Short answer

- **Feasible, and the zip does not need rebuilding.** No tool reads a `.trip.zip` itself. Each needs a small
  **exporter** that reads the bundle and writes that tool's own files. Everything the tools want is already in the
  bundle or can be computed from it (camera view per place, smoothed track).
- **The real cost is hosting, not conversion.** The static tools want a web folder with photo URLs. Someone has to
  put that folder online.
- **Best first target: the MapLibre storytelling templates.** Free, no account or key, static files, and MapLibre can
  place the map picture by its four corners, exactly as the bundle records it.

## What decides it

| Tool | Licence, last push | How it takes a story | Recorded track | Map picture (4 corners) | Photos per place |
|---|---|---|---|---|---|
| [Digital Democracy MapLibre storymap](https://github.com/digidem/maplibre-storymap) | BSD-style, 2024-11 | `config.js` + a map style | Yes, as a GeoJSON source in the style | Yes (MapLibre `image` source) | One `image` field; more as HTML in the text |
| [opengeos MapLibre storymaps](https://github.com/opengeos/maplibre-gl-storymaps) | MIT, 2026-11 | `config.js` + a map style | Yes, same way | Yes, same way | Same |
| [uMap](https://github.com/umap-project/umap) | AGPL-3, active | `.umap` file import; slideshow mode | Yes, a line layer | No image layer found | Several, with `{{url}}` in the popup |
| [Leaflet Storymaps with Google Sheets](https://github.com/HandsOnDataViz/leaflet-storymaps-with-google-sheets) | MIT, 2026-10 | `Chapters.csv` + `Options.csv` | Yes, `GeoJSON Overlay` column | Not without code (Leaflet places images in a rectangle only) | One `Media Link` |
| [StoryMapJS](https://github.com/NUKnightLab/StoryMapJS) | MPL-2.0, 2026-09 | One JSON file of slides | **No**: it only draws lines between slides | No (tile or zoomable-image basemaps only) | One per slide, with caption and credit |
| [TerriaJS](https://github.com/TerriaJS/terriajs) | Apache-2.0, active | Init JSON with `stories` | Yes (GeoJSON or GPX items) | Not checked | As HTML in the story text (not checked) |
| [MapStore GeoStory](https://github.com/geosolutions-it/MapStore2) (also in [GeoNode](https://github.com/GeoNode/geonode), GPL) | BSD-style, active | JSON import; **GeoCarousel** is the Map Tour equivalent | Map layer (not checked) | Not checked | Cards with media (not checked) |
| [Re:Earth Visualizer](https://github.com/reearth/reearth-visualizer) | Apache-2.0, active | Project import that includes stories | Not checked | Not checked | Not checked |
| [Curatescape](https://github.com/CPHDH/Curatescape) | No licence detected, 2026-12 | Items and "Tours" inside Omeka Classic | Not checked | Not checked | Files per item |
| [Closeread](https://github.com/qmd-lab/closeread) (Quarto), [Scrollama](https://github.com/russellsamora/scrollama) | MIT | Building blocks, not tour apps | We would write the map code | We would write it | Any |

## Effort and verdict

Ranges are for one person with an agent, assume the formats are as read, and **exclude hosting**.

| Tool | Verdict | Effort for an exporter | Needs to run |
|---|---|---|---|
| MapLibre templates (either) | **Do first** | 0.5–1 day | Any static web host |
| StoryMapJS | Easy, but loses the track | under half a day | Static host for JSON and photos (or its online editor, not checked for import) |
| Leaflet + Sheets | Easy; one photo per chapter | under half a day | Static host |
| uMap | Good for "the walk on a map"; slideshow rather than a story page | 0.5–1 day | A uMap server (public ones exist) plus a host for photos |
| TerriaJS | Possible; its docs say stories are hard to write by hand | 1–3 days | A Terria site |
| MapStore / GeoNode | Possible; read the GeoCarousel JSON first | 2–4 days | A MapStore or GeoNode server |
| Re:Earth | Unknown until the export format is read | unknown | Re:Earth server or cloud |
| Curatescape | A museum-style system, large for one walk | unknown | Omeka Classic server |

**Not worth doing:** [Odyssey.js](https://github.com/CartoDB/odyssey.js) (archived 2015),
[Esri's classic Map Tour template](https://github.com/Esri/storymap-tour) (archived; classic Story Maps are retired),
and [Mapbox Storytelling](https://github.com/mapbox/storytelling) itself, which needs a Mapbox token (the MapLibre
templates are its open descendants).

## Rules any exporter must follow

1. **Escape text.** Bundle text is plain; the MapLibre templates insert descriptions and captions as HTML.
2. **Strip photo metadata.** The bundle keeps EXIF on purpose, so each photo carries GPS position and time. Remove
   it before the files go on a public host, keeping the orientation flag or the photo shows sideways.
3. **Keep alt text and credit.** Several templates have no field for alt text; put images in the story HTML where
   that is the only way to carry it.
4. **Say what was dropped** (extra photos, the track, the map picture) instead of dropping it silently.
5. **Mind the basemap's terms.** OpenStreetMap's public tiles are for light use with attribution; a published story
   with real traffic needs another tile source.

## Bundle changes worth considering later (none required)

All are additions, which version 1 readers must already ignore if unknown: a per-place camera view (zoom, bearing),
photo heading (backlog item 6), and a story-level summary and author.
