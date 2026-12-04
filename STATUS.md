---
schema_version: 2
id: map-tour-mobile
name: Map Tour Mobile
domain: work
confidential: false
state: active
health: green
priority: 0
next_action: "S1: capture the public test Map Tour JSON and add it as fixtures for the trip-bundle implementation."
updated: 2026-12-03
extra:
  agents: [copilot-enterprise, claude]
  phase: S1 fixture capture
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
(this file, agent rules, hooks, ADR-001 and ADR-002). A two-place public
StoryMaps test is available at
`https://storymaps.arcgis.com/stories/e47625fe3aa44c9dbcd587c2020f52f9`.
No app or publisher implementation code has been written.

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

## Next

- [ ] Work-machine clone: set the repo-local noreply identity and run `scripts/install-hooks.sh`; owner decides whether to rewrite the five commits that carry the work email
- [ ] S0: owner adds the work-registry row and the hybrid-row note from an approved surface
- [ ] S1: owner builds a 2-place guided Map Tour by hand (one place with photos, one text-only; web map basemap); its JSON is committed as fixtures. The track is not needed here: the web map specification documents how a track is stored. Adding the GPX exported from Geo Trail Maps is an optional extra fixture
- [ ] S2: trip bundle schema; photo points and bundle export in the app; own applicationId, signing key and release workflow; owner picks the display name
- [ ] S3: publisher `maptour` against the S1 fixtures, then `pretrip` (media layer), then `--data-driven`
- [ ] S4: open exporters — StoryMapJS, MapLibre storymap, Terria; GeoStory/Odyssey assessment note
- [ ] S5 (later): in-app upload with OAuth PKCE; GeoTIFF in the app; iOS assessment

See `session-logs/` for what actually happened in each session.
