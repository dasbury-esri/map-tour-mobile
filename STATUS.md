---
schema_version: 2
id: map-tour-mobile
name: Map Tour Mobile
domain: work
confidential: false
state: active
health: green
priority: 0
next_action: "Owner: build merge/upstream-2026-12-13 (upstream merge), try it on the phone, then it goes into main."
updated: 2026-12-13
extra:
  agents: [copilot-enterprise, claude]
  phase: in-app publish to ArcGIS StoryMaps working
---

# Map Tour Mobile

An Android app, forked from Geo Trail Maps, for field trips with a GeoPDF:
it shows the live GPS position on the map, records a track, and records
points (photo optional, text-only allowed). The trip is exported as an open
trip bundle, and a Python publisher turns that bundle into an ArcGIS StoryMaps
Map Tour. The publisher can also make a pre-trip web map from a GeoPDF or
GeoTIFF, and export to open storytelling tools (StoryMapJS, MapLibre storymap,
Terria). Design: `docs/decisions/ADR-002-architecture.md`.

## Current state

As of 2026-12-13: `main` also has USGS and Forest Service topo downloads, the Open Camera choice and the direction
cone on the web map (owner tried downloads and the cone on the phone). Upstream Geo Trail Maps' 18 newer commits are
merged on branch `merge/upstream-2026-12-13`, not yet built or tried.

As of 2026-12-07. **PathCast** (the working name) records a track and places with photos on an imported GeoPDF and
publishes the trip as a private draft ArcGIS StoryMaps Map Tour with a web map, **from inside the app**: seen on the
owner's phone with build `.21` (four places with photos and a map picture, under 10 seconds; the story opened in the
builder on a computer). The app signs in with OAuth PKCE (ADR-004, proposed) and runs the project's Python publisher
through Chaquopy. The same publisher also runs from a computer or Termux. `main` carries the in-app publish since the
merge `7e8169a`; build `.23` of `main` (commit `fb211d8`, pre-release) compiled and passed its tests on 2026-12-07 and published from the phone (owner, 2026-12-07). Build `.24` (smoothing, background publishing) was tried on the phone: background publishing works. Build `.25` (green 2026-12-07; publishing a tour and the photo credit seen on the phone 2026-12-12, cancel not reported) adds cancel, PathCast's privacy policy, "Publish tour…", standing-still wander removal and the ArcGIS-name photo credit. Not yet done: an
organisation or social sign-in completed, a long publish with the app in the background, a privacy policy that
mentions sign-in and uploads, AI alt text, open exporters. Open owner decisions: the permanent app name, package and
icon; whether the repo moves out of `dasbury-esri`; older logs that name personal machines. The ranked list is
`docs/backlog.md`. The trip bundle format (v1) shared by app and publisher is `docs/trip-bundle-v1.md`.

The workspace prompt files `session-log.prompt.md` and `update-status.prompt.md`
were migrated to two skills under `.agents/skills/` for Copilot Agent Host.
Structural frontmatter and folder-name checks passed. A separate Agent Host
session discovered both skills, while representative invocation attempts
confirmed that `disable-model-invocation: true` keeps both as explicit-only
skills. With runtime behavior verified, the original prompt files were removed
and no migration cleanup remains pending.

The Chat Customizations Evaluations diagnostics for `update-status` were also
resolved: schema selection, missing schema handling and overlong `next_action`
confirmation are now explicit. Dates use the owner's time zone
(America/Los_Angeles), not UTC (template v5). Both skills are now part of the
work-repo template (v5) for future hybrid repos, and session logs must list
every item created outside the repo.

Five commits pushed from the work machine carry the work email address as
author. The fork is public, so that address is now in public history; how to
handle it is an open owner decision.

Target: a working prototype for the StoryMaps idea-a-thon planning session on
Monday 2026-12-07.

## Done

- [x] Fork created on GitHub (owner, 2026-12-03)
- [x] Tracking scaffold, hook wrappers, ADR-001 (fork branching), ADR-002 (architecture)
- [x] Public 2-place Map Tour test (StoryMaps) shared for validation
- [x] S1: test tour captured as fixtures (2026-12-03)
- [x] S3 (part): publisher `maptour` — GPX + photos → draft guided Map Tour + track web map (2026-12-03)

## Next

- [ ] Work-machine clone: set the repo-local noreply identity and run `scripts/install-hooks.sh`; owner decides whether to rewrite the five commits that carry the work email
- [ ] S0: owner adds the work-registry row and the hybrid-row note from an approved surface
- [ ] S1 follow-ups (optional): a tour with a web map basemap; a data-driven tour; the owner-only draft resource
- [x] S2: trip bundle schema; photo points and bundle export in the app; dev applicationId, signing key and release workflow
- [ ] Owner picks the permanent display name, package and icon
- [x] S3: publish checked in the builder; the map picture as a media layer
- [ ] `--data-driven`
- [ ] S4: open exporters — StoryMapJS, MapLibre storymap, Terria; GeoStory/Odyssey assessment note
- [x] S5 (part): in-app upload with OAuth PKCE (2026-12-07)
- [ ] GeoTIFF in the app; iOS assessment

See `session-logs/` for what actually happened in each session.
