# Backlog

Ranked 2026-12-05, after the first field walk and before the StoryMaps planning
session (2026-12-07). The owner reorders it; this file is the one home for what
is not yet built. `*` = touches upstream (Geo Trail Maps) files, a future merge
cost. Effort is a range for one person with an agent, and assumes the existing
CI build loop (about 5 minutes a build, plus the owner's phone test).

## In order

| # | Item | Why it ranks here | Effort |
|---|---|---|---|
| 1 | ~~In-app track trim~~ **done, seen on a phone 2026-12-05** | A "Trim" button on a finished track's sheet (handles, step buttons, sketch, confirm). Moving time and ascent are dropped, not guessed. | Follow-ups, only if wanted: drag the ends on the map; an undo |
| 1b | ~~Map picture in the bundle (`map.image`)~~ **done; worked end to end on a phone. The picture covers the area around the trip (build .11): seen 2026-12-06, sharp but cropped too tight; margin doubled, see 1d** | Publish tour… draws the map around the route and writes `map.jpg` with its corners; the publisher shows it under the track as a media layer. | Check sharpness on the next walk |
| 1c | ~~Story for a trip with no places~~ **done 2026-12-06** | A trip with a track and no places gets an empty Map Tour over the track, to add places or photos in the builder (owner confirmed it opens). | — |
| 1d | ~~Map picture: around the trip, or the whole map~~ **compiled, not yet reported tried** | A choice in Publish tour… (Around the route / Whole map) with a one-line trade-off under it; "Whole map" draws the whole page at the pixel limit. The margin was doubled earlier. | Check how soft the whole map is on a 13 km quad and on a large map |
| 1e | ~~Undo for Trim~~ **compiled, not yet reported tried** | A trimmed track keeps the original (`Feature.untrimmed`, stored with the map's features); "Undo trim (+N points)" in the track's sheet restores it, hidden once the track has been continued. | Storage doubles for a trimmed track; nothing prunes the original |
| 2 | **AI-written alt text** in the publisher | The owner's requirement from the start; builder parity. Decision first: which model, and whether photos may leave the machine. | 0.5–1 day once the service is chosen |
| 3 | ~~Rename the trip from the map's header~~ **done, seen on a phone 2026-12-07** | Tap the map's name, or ⋮ → Name this tour…: a name kept per map, shown under the header and used as the default title of Publish tour…. | — |
| 4 | ~~Datum handling for other imported maps~~ **compiled, not yet reported tried** | NAD27 maps (OGC geographic, UTM on Clarke 1866, ISO 32000) are shifted to WGS84 inside the continental US, like TopoView's polyconic ones; elsewhere nothing moves and the older-datum warning stays. Other old datums (ED50, OSGB, Tokyo, Pulkovo) still only warn. | The 3-parameter shift is about 4 m off NADCON in California, unchecked elsewhere; a NADCON grid in the app would be exact (the grid is a few MB) |
| 5 | ~~Use the topo in the tour~~ **done 2026-12-05** | Media layer from the map picture, per ADR-003; confirmed in Map Viewer by the owner. The picture is a JPEG made in the app, or from `--map-image` with a world file. | — |
| 6 | **Photo heading** (from EXIF `GPSImgDirection`, or the phone's compass) → optional `heading` in the bundle | Raised by the owner; a stretch goal for oriented imagery. Carrying the data is small; using it is the large part. Three photo files of 2026-12-12 (two credited as camera photos) carry no EXIF at all, so no direction: it would have to come from the phone's compass or the camera app's settings. | 1 day to carry; the use is a separate project |
| 7 | **Open exporters** (StoryMapJS, MapLibre storymap, Terria) | The "also feeds open tools" goal. Reviewed 2026-12-07: `docs/open-storytelling-tools-review.md` (MapLibre templates first; the zip needs no rebuild). | see the review |
| 8 | ~~Publish from the phone~~ **done in the app** (Chaquopy runs the publisher; ArcGIS sign-in per ADR-004, active). Seen on a phone 2026-12-07: publishing, also with the screen locked or another app in front. Cancel button and `docs/privacy-policy.md` compiled, not yet reported tried. | Open: an organisation or social sign-in completed once (owner is checking social), and a Kotlin port only if the 22 MB or the Python layer becomes a problem. Termux fallback: `docs/publish-from-the-phone.md`. | — |
| 9 | **Vector tile basemaps** and a managed ArcGIS key | Faster tile loading. Production use needs the key's use approved by a manager. | 1–2 weeks (new rendering work) |
| 10 | **Photos in KML/GPX exports; orphaned-photo cleanup; captions in the app** * | Housekeeping; nothing is lost today. | 1 day together |
| 11 | **GeoTIFF in the app** | A GDAL conversion works today. | 1–2 weeks |
| 12 | **`--data-driven` tours** | Only if a hosted layer is wanted; needs publish privileges. | 2–3 days |
| 13 | **iOS** | Not started; decide after the planning session. | Unknown |
| 14 | **A map catalog ("store") for GeoPDFs**: find and import maps inside the app, without a proprietary lock-in (stretch goal, owner, 2026-12-07; 2026-12-13: "start with well know sources (USGS, USFS, NPS) but also allow custom sources") | One small adapter per built-in source; no parsing of arbitrary websites. Custom sources: paste a direct PDF link, or publish an open catalog file (a plain JSON list of maps with area, link, licence and datum). **USGS** (tested 2026-12-13): the TNM Access API answers a bounding-box query with US Topo geospatial PDFs and links, 34 to 54 MB each, several editions per quad, so take the newest and show the size. **USFS** FSTopo (read, not tested): from the Forest Service Geodata Clearinghouse; whether its PDFs carry georeferencing the app reads is unchecked. **NPS** (tested): the three park map PDFs checked carry no georeferencing (the same check finds it in the Joaquin Miller map), so they could not be placed without a georeferencing feature. Licences per source still to be written down. | USGS first; design note for the rest |
| 15 | **Update a story instead of making a new one** | Every publish makes another story and web map. The bundle's stable ids were meant for this. | 2–3 days |
| 16 | **Pre-trip web map from a GeoPDF** (`pretrip` in the original plan) | A map chosen before the walk becomes the tour's basemap; today only an existing web map id can be passed (`--webmap`). | 1–2 days |
| 17 | ~~Credit camera photos with the ArcGIS profile name~~ **done; seen on a phone 2026-12-12** | "Photo: First Last", falling back to the username, only for photos taken with the phone's camera from PathCast; gallery photos may belong to someone else. Never replace a typed credit. Note: today the app pre-fills the **last typed credit** on new photos, gallery ones included. It puts a real name into stories that may be made public, so it needs a setting and a line in the privacy policy. Decide: filled at capture (needs the name saved at sign-in) or at publish (needs the bundle to mark camera photos). | 0.5–1 day |
| 18 | **Remove photo metadata when publishing** (offered, not requested) | Photos are uploaded as they are, metadata included (checked in an offline build). One checked in a public story carried none, for a reason not known; so did the three photo files in a tour of 2026-12-12. | 0.5 day |
| 19 | **A line width per track or trail** (owner, 2026-12-13: "maybe both?") | The global setting covers one tour's track. Per line needs a new field on `Feature`, its JSON and the trip bundle, an editor control, and a choice about the web map. | 0.5 to 1 day |
| 20 | **Several PDFs on one map** (owner, 2026-12-13) * : a list under Layers to show and hide them, not Avenza's "Collection", which swaps maps as the view moves and is hard to control where scales overlap | USGS quads mosaic with their collars cut off; the app already reads each PDF's map frame (neatline). Other maps, such as EBRPD's, are harder: overlapping scales, order, opacity. The map view is built around one PDF's page, so drawing several is the large part; the background tiles' warping onto the page may carry it. Design note first, then two neighbouring quads. | Large, and testing-heavy |
| 21 | **Offer the dark-theme fix to Geo Trail Maps** | Upstream has the same light window theme, so with the phone's expanded dark theme its colors invert too. A branch from `upstream/main` with the one new file (ADR-001). Not reported. | under an hour |

## Decisions, not code

- The permanent app name, package ID and icon; and whether the repo moves out
  of `dasbury-esri` (deferred until after the planning session).
- Which image model writes alt text, and under what data rules (item 2).
- Older session logs name the owner's personal machines and services, which
  `CONVENTIONS.md` says tracked content should not. History keeps them either
  way; the owner decides whether to rewrite the files going forward.
