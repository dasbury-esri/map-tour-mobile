# Trip bundle, version 1

A **trip bundle** is the one file a field trip travels in: from the app to the
publisher, and from the publisher to any other storytelling tool. It is a ZIP
file named `<anything>.trip.zip`, or the same tree unzipped into a folder.
Design context: `docs/decisions/ADR-002-architecture.md`.

The machine-readable contracts are:
- `schema/trip-bundle/manifest-v1.schema.json`
- `schema/trip-bundle/trip-v1.schema.json`

This page explains them. Where the two disagree, the schemas win.

## Layout

```
manifest.json        required  what the bundle is
trip.geojson         required  places and lines (RFC 7946 GeoJSON)
photos/              optional  JPEG or PNG files referenced from trip.geojson
track.gpx            optional  the same lines and places as GPX 1.1, for GPX-only tools
```

- All paths inside the bundle are relative, use `/`, and stay inside the
  bundle: no leading `/`, no `..`.
- Readers ignore files they do not know. Writers may add files, but only
  under `x-<writer>/` folders.

## `manifest.json`

```json
{
  "format": "trip-bundle",
  "version": 1,
  "title": "Chamberlain Creek Falls Loop",
  "created": "2026-12-03T21:40:00Z",
  "creator": {"name": "maptour-publisher", "version": "0.4.0"},
  "map": {"name": "Jackson Demonstration State Forest.pdf", "bounds": [-123.62, 39.38, -123.55, 39.42]},
  "webmap_item_id": "8829db8eaad34345b4403b074f14c24d"
}
```

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | Always `"trip-bundle"`. |
| `version` | yes | `1`. A reader refuses a version it does not know. |
| `title` | yes | Trip title. The default story title. |
| `created` | yes | When the bundle was written, as an RFC 3339 time with an offset. |
| `creator` | yes | The `name` and `version` of the app or tool that wrote the bundle. |
| `map` | no | The field map used on the trip: `name` (for example the GeoPDF's file name) and `bounds` (`[west, south, east, north]` in degrees). The map file itself is not part of the bundle. |
| `webmap_item_id` | no | The ArcGIS web map chosen before the trip (pre-trip). The publisher uses it as the tour basemap. |

## `trip.geojson`

This is a GeoJSON `FeatureCollection` (RFC 7946), so coordinates are WGS84
`[longitude, latitude]` or `[longitude, latitude, elevation_m]`. Every feature
has a `properties.id`, a UUID that stays the same each time the same trip is
exported. That stable id is meant to let a later run update a story instead of
duplicating it (not built yet). The app keeps the ids it assigns. The
publisher, writing a bundle from GPX, derives each id from the feature's
position, time and name, so the same GPX gives the same ids.

### Places: `Point` features

| Property | Required | Meaning |
|---|---|---|
| `id` | yes | UUID. |
| `kind` | yes | `"place"`. |
| `title` | yes | The place's name (may be `""`). |
| `description` | no | Plain text. A blank line separates paragraphs. Never HTML. |
| `time` | no | When the place was recorded, as RFC 3339 with an offset. It orders the tour. |
| `photos` | no | Photo objects: `path` (required, under `photos/`), `caption`, `alt` (alt text for screen readers), `taken` (RFC 3339). Order is display order. StoryMaps shows at most 5. The publisher keeps `caption` and `alt` in bundles it rewrites, but does not put them in the story yet: the builder's form for them has not been captured. |

A photo-only place is simply a place whose `title` is still empty or a
placeholder.

### Lines: `LineString`, `MultiLineString` or `Polygon` features

| Property | Required | Meaning |
|---|---|---|
| `id` | yes | UUID. |
| `kind` | yes | `"track"` (recorded by GPS), `"line"` (drawn by hand) or `"area"` (a `Polygon`). |
| `name` | no | Display name. |
| `coordinateProperties.times` | no | One RFC 3339 time (or `null`) per vertex, shaped exactly like `coordinates`. The publisher uses these to place untimed photos on the track. |

`coordinateProperties.times` follows the convention of the widely used
`@tmcw/togeojson` converter, so GPX converted elsewhere carries its times in the
same place.

## Rules for writers

- **Times** are RFC 3339 with an explicit offset (`Z` or `±hh:mm`), never naïve.
- **Photos:**
  - files are referenced by `path` exactly once each;
  - JPEG files keep their EXIF, because the publisher reads capture time,
    orientation and size from it;
  - the file name is free, but must be unique in `photos/`.
- **`track.gpx`**, if written, must contain the same places (as `<wpt>`) and
  lines (as `<trk>`) as `trip.geojson`. It is a convenience copy; `trip.geojson`
  is authoritative.

## Rules for readers

- Check `format` and `version` first; refuse anything else.
- Resolve photo paths against the bundle root and reject any that escape it.
- A photo listed in `trip.geojson` but missing from `photos/` is a warning, not
  a failure.
- Ignore unknown properties, so later versions can add fields without breaking
  older readers.

## Producing and reading bundles today

- **Make a bundle:** the publisher's `trip` command writes one from a GPX file
  and photos:
  `python3 publisher/run.py trip walk.gpx --photos photos/ --out walk.trip.zip`.
  `--out` a folder name writes it unzipped, which is easier to edit.
  `--webmap <item id>` records a pre-trip web map.
- **Read a bundle:** `maptour` accepts a `.trip.zip` or an unzipped bundle
  folder. A `webmap_item_id` in the manifest becomes the tour basemap unless
  `--webmap` is given.
- **The app:** S2 will add a "Share trip" export that writes the same format
  from the phone.
