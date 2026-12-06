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
| 1 | ~~In-app track trim~~ **built 2026-12-05, not yet seen on a phone** | A "Trim" button on a finished track: a slider with two handles, a sketch of what stays, step buttons, a confirm. Cuts points, times, elevations and breaks; moving time and ascent are dropped, not guessed. | Follow-ups: trim a track by dragging on the map; an undo |
| 1b | ~~Map picture in the bundle (`map.image`)~~ **built 2026-12-05, not yet compiled or seen on a phone** | Download trip… draws the part of the map around the trip at up to about 8 million pixels (at most 288 dpi) and writes `map.jpg` with its corners. First version drew the whole page and was too blurry on a big map (9.6 m a pixel); the owner confirmed it worked end to end. | Sharper (tiled render) only if the owner finds it too soft |
| 2 | **AI-written alt text** in the publisher | The owner's requirement from the start; builder parity. Decision first: which model, and whether photos may leave the machine. | 0.5–1 day once the service is chosen |
| 3 | **Rename the trip from the map's header** * | Small; the title is what the tour shows. | 2–4 hours |
| 4 | **Datum handling for other imported maps** * | USGS TopoView PDFs (polyconic, NAD27) are now read and shifted (2026-12-05, `OldMaps.kt`). Other NAD27 maps (UTM, geographic, ISO PDFs) still show the older-datum warning and aren't shifted. The 3-parameter shift is checked in California only; the NADCON grid would be exact. | 1–2 days: read the PDF's datum, convert the corners, test on a real quad |
| 5 | **Use the topo in the tour** (a media layer from the bundle's `map.pdf`, per ADR-003) | The reason the field map exists. Media layers take JPEG/PNG and need only "create content". The web map JSON is learned from a hand-made example (`fetch`). | 3–5 days |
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
