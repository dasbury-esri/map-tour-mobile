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
| 1 | ~~In-app track trim~~ **done, seen on a phone 2026-12-05** | A "Trim" button on a finished track's sheet (handles, step buttons, sketch, confirm). Moving time and ascent are dropped, not guessed. | Follow-ups, only if wanted: drag the ends on the map; an undo |
| 1b | ~~Map picture in the bundle (`map.image`)~~ **done; worked end to end on a phone. The picture covers the area around the trip (build .11): seen 2026-12-06, sharp but cropped too tight; margin doubled, see 1d** | Download trip… draws the map around the trip and writes `map.jpg` with its corners; the publisher shows it under the track as a media layer. | Check sharpness on the next walk |
| 1c | ~~Story for a trip with no places~~ **done 2026-12-06** | A trip with a track and no places gets an empty Map Tour over the track, to add places or photos in the builder (owner confirmed it opens). | — |
| 1d | **Map picture: around the trip, or the whole map** | Owner, 2026-12-06 (after seeing the cropped topo): a wider margin, and a choice of the whole original map at lower resolution. The margin is doubled in the next build. The choice has to be made in the app (a "Map picture" choice in Download trip…, written into the bundle), because only the app can draw the PDF; the publisher, plain Python, can only use the picture(s) it is given. If the choice should be made at publish time, the bundle would carry both pictures. | 1 day (one picture, the app's choice); 2 days (both in the bundle) |
| 1e | **Undo for Trim** | Owner, 2026-12-06: trim worked, but an edit can be too aggressive. Simplest: after confirming, a snackbar "Cut N points. Undo" that puts the original back (lasts while the app is open); better: keep the untrimmed track, so Trim can be undone later, and exports use the trimmed one. | 0.5 day (snackbar); 1-2 days (kept original) |
| 2 | **AI-written alt text** in the publisher | The owner's requirement from the start; builder parity. Decision first: which model, and whether photos may leave the machine. | 0.5–1 day once the service is chosen |
| 3 | ~~Rename the trip from the map's header~~ **built 2026-12-06, not yet compiled or seen** | Tap the map's name, or ⋮ → Name this trip…: a name kept per map, shown under the header and used as the default title of Download trip…. | — |
| 4 | ~~Datum handling for other imported maps~~ **built 2026-12-06, not yet compiled** | NAD27 maps (OGC geographic, UTM on Clarke 1866, ISO 32000) are shifted to WGS84 inside the continental US, like TopoView's polyconic ones; elsewhere nothing moves and the older-datum warning stays. Other old datums (ED50, OSGB, Tokyo, Pulkovo) still only warn. | The 3-parameter shift is about 4 m off NADCON in California, unchecked elsewhere; a NADCON grid in the app would be exact (the grid is a few MB) |
| 5 | ~~Use the topo in the tour~~ **done 2026-12-05** | Media layer from the map picture, per ADR-003; confirmed in Map Viewer by the owner. The picture is a JPEG made in the app, or from `--map-image` with a world file. | — |
| 6 | **Photo heading** (from EXIF `GPSImgDirection`, or the phone's compass) → optional `heading` in the bundle | Raised by the owner; a stretch goal for oriented imagery. Carrying the data is small; using it is the large part. | 1 day to carry; the use is a separate project |
| 7 | **Open exporters** (StoryMapJS, MapLibre storymap, Terria) | The "also feeds open tools" goal. | 1–2 days each; the first is the proof |
| 8 | **Publish from the phone** (button in the app; today: Termux, `docs/publish-from-the-phone.md`) | Removes the Termux step. Three routes, see the 2026-12-07 note in the session log: a button that hands the zip to Termux (days, owner's phone only); the publisher run inside the app (Chaquopy, about a week, needs OAuth sign-in); or a Kotlin port (2-3 weeks). | see note |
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
