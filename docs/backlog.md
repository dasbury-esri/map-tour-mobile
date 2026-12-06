# Backlog

Ranked 2026-12-05, after the first field walk and before the StoryMaps planning
session (2026-12-07). The owner reorders it; this file is the one home for what
is not yet built. `*` = touches upstream (Geo Trail Maps) files, a future merge
cost. Effort is a range for one person with an agent, and assumes the existing
CI build loop (about 5 minutes a build, plus the owner's phone test).

## Before the planning session

Nothing needs building. What remains is the owner's rehearsal: one short fresh
walk, Download trip…, publish, check the story; and the screen-sharing setup.

## After it, in order

| # | Item | Why it ranks here | Effort |
|---|---|---|---|
| 1 | **In-app track trim** (start and end) * | Raised in the field. The publisher can trim by time, but a walker can't know that at the trailhead. | 1–2 days: a trim sheet on a track, with the stats and drawing kept right |
| 2 | **AI-written alt text** in the publisher | The owner's requirement from the start; builder parity. Decision first: which model, and whether photos may leave the machine. | 0.5–1 day once the service is chosen |
| 3 | **Rename the trip from the map's header** * | Small; the title is what the tour shows. | 2–4 hours |
| 4 | **Datum handling for imported maps** * | NAD27 topos sit about 95 m off (found 2026-12-05); the app already warns about an older datum on import but doesn't shift. The fix today is a GDAL step before import. | 1–2 days: read the PDF's datum, convert the corners, test on a real quad |
| 5 | **Use the topo in the tour** (`pretrip`: media layer from a GeoPDF/GeoTIFF) | The reason the field map exists. Whether a "create content" account can store it is unconfirmed (ADR-002). | 3–5 days, mostly the Map Viewer JSON, learned from a hand-made example |
| 6 | **Photo heading** (from EXIF `GPSImgDirection`, or the phone's compass) → optional `heading` in the bundle | Raised by the owner; a stretch goal for oriented imagery. Carrying the data is small; using it is the large part. | 1 day to carry; the use is a separate project |
| 7 | **Open exporters** (StoryMapJS, MapLibre storymap, Terria) | The "also feeds open tools" goal. | 1–2 days each; the first is the proof |
| 8 | **Publish from the phone** (OAuth sign-in, upload) | Removes the second machine. Large; wait for the planning session's answer on who would use it. | 2–3 weeks |
| 9 | **Vector tile basemaps** and a managed ArcGIS key | Faster tile loading. Production use needs the key's use approved by a manager. | 1–2 weeks (new rendering work) |
| 10 | **Photos in KML/GPX exports; orphaned-photo cleanup; captions in the app** * | Housekeeping; nothing is lost today. | 1 day together |
| 11 | **GeoTIFF in the app** | A GDAL conversion works today. | 1–2 weeks |
| 12 | **`--data-driven` tours** | Only if a hosted layer is wanted; needs publish privileges. | 2–3 days |
| 13 | **iOS** | Not started; decide after the planning session. | Unknown |

## Decisions, not code

- The permanent app name, package ID and icon; and whether the repo moves out
  of `dasbury-esri` (deferred until after the planning session).
- Which image model writes alt text, and under what data rules (item 2).
- Older session logs name the owner's personal machines and services, which
  `CONVENTIONS.md` says tracked content should not. History keeps them either
  way; the owner decides whether to rewrite the files going forward.
