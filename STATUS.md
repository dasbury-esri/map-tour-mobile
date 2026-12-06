---
schema_version: 2
id: map-tour-mobile
name: Map Tour Mobile
domain: work
confidential: false
state: active
health: green
priority: 0
next_action: "Owner: rerun the build (run 47622860988 failed resolving the Kotlin plugin, likely transient); then Download trip… on a walk and publish: is the map picture sharp now? Confirm where Trim is in docs/using-pathcast.md. Then: rename trip from header, AI alt text, open exporters."
updated: 2026-12-03
extra:
  agents: [copilot-enterprise, claude]
  phase: S3 publisher maptour — first real run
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

The fork exists on GitHub as `dasbury-esri/map-tour-mobile` and its `main`
matches upstream Geo Trail Maps v0.9.17, plus the project-tracking scaffold
(this file, agent rules, hooks, ADR-001 and ADR-002). The owner's hand-built
two-place guided tour (`e47625fe3aa44c9dbcd587c2020f52f9`, public) is captured
as S1 fixtures in `publisher/tests/fixtures/s1-guided-tour-2026-12-03/`, with
notes on how the story stores places, photos and points. That tour uses the
default basemap, so how a tour refers to a web map basemap is still unknown.
The publisher's `maptour` command (`publisher/`, standard-library Python) is
built. It turns a GPX file plus photos into a private draft StoryMap with a
guided tour, and a web map that shows the track. Photos that match no
waypoint become places of their own, so a track-only GPX (the owner's
Chamberlain Creek Falls Loop export) works. The tour's web map basemap
reference is confirmed against the builder (S1b fixture). Optional `--smooth-track`
(scaled to match ArcGIS Pro's PAEK tolerance, checked on one track) and
`--move` (place a photo point at given coordinates or at a track time) were
added on the owner's request. The owner's first real publish (2026-12-03) made a
story and web map, but the track layer failed to load in Map Viewer and the
draft's "Open Story" button did nothing. Both causes were found and fixed in
publisher 0.2.0. The owner's 0.2.0 run showed the track in Map Viewer and in
the story; the tour then opened zoomed far out. 0.3.0 adds an opening view
fitted to the trip (no closer than about 1:10,000) and the two settings the
builder adds when it publishes. The owner's 0.3.0 run confirmed both: the
draft's item page offers only Edit Story, and the tour settles at about
1:10,000 on the place. 0.4.0 remembers the sign-in (username and token, never
the password) between runs. The trip bundle format (v1), shared by the app and the
publisher, is written down in `docs/trip-bundle-v1.md` and
`schema/trip-bundle/`; the publisher's `trip` command writes bundles and
`maptour` reads them. Both schemas were checked with the third-party
`jsonschema` package (2026-12-03). Owner decisions, 2026-12-03: the app's
working name is **PathCast**; the repo stays in `dasbury-esri` until after the
planning session the week of 2026-12-07; each place gets a title and a
description, and photo alt text should be AI-generated as in the StoryMaps
builder. Its tests compare the
generated story with the S1 fixture and run the upload against a fake server;
it has not yet been run against ArcGIS Online. No app code has been written.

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
- [ ] S2: trip bundle schema; photo points and bundle export in the app; own applicationId, signing key and release workflow; owner picks the display name
- [ ] S3: first real `maptour --publish` run checked in the builder; then `pretrip` (media layer), then `--data-driven`
- [ ] S4: open exporters — StoryMapJS, MapLibre storymap, Terria; GeoStory/Odyssey assessment note
- [ ] S5 (later): in-app upload with OAuth PKCE; GeoTIFF in the app; iOS assessment

See `session-logs/` for what actually happened in each session.
