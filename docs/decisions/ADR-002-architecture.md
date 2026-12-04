# ADR-002: Architecture: trip bundle, reference publisher, Map Tour path

## Status

proposed

## Context

The goal is to take a field trip with a GeoPDF on the phone, record a GPS track
and points (photo optional, text-only allowed), and turn the result into an
ArcGIS StoryMaps Map Tour. The same result should also be usable in open
storytelling tools: the MapLibre GL JS + Digital Democracy storymap, StoryMapJS,
GeoStory, Carto Odyssey and Terria.js. An optional pre-trip step saves an ArcGIS
web map, with or without the GeoPDF or a GeoTIFF.

What we found on 2026-12-03, from documentation only (ADR-015: nothing here has
been tested yet):

- The ArcGIS API for Python (`arcgis.apps.storymap`) only *reads* existing
  `MapTour` and `ExpressMap` blocks; it documents no way to create one.
  `StoryMap`, `Image` and `arcgis.map.Map` can create. So building any tour
  means writing the story's tour JSON ourselves, and Esri does not document that
  schema.
- A tour built from places stores up to 5 images per place and needs only the
  *create content* privilege. A data-driven tour needs a hosted point layer
  (attachments or an image-URL field), so it needs *publish hosted feature
  layers*. Either kind can use a web map as its basemap, and that web map's
  layers (the GPS track) are shown.
- A GeoPDF or GeoTIFF cannot be a web map layer directly. The cheapest route is
  a web map *media layer*: a PNG placed by control points and stored as a web
  map resource. We expect this to need only create content; that is unconfirmed.
- Geo Trail Maps already parses both GeoPDF georeferencing encodings, renders
  the PDF in an isolated process and records tracks. It has no photos and no
  upload.
- The ArcGIS Maps SDK for Kotlin can open GeoPDF, but only under a Standard
  license. That does not suit a free, open app.

## Decision

1. **Trip bundle** (`.trip.zip`) is the interchange format between every part
   of the system:
   - `trip.geojson`: the track as a timed LineString, plus points with `title`,
     `description`, `time` and `photos[]`;
   - `photos/`;
   - `track.gpx`;
   - `manifest.json`: schema version, map source, GeoPDF bounds and control
     points, an optional pre-trip `webmap_item_id`, and an optional rendered
     `map.png`.

   Its contract is a JSON Schema in `schema/` (the `trip-bundle` schema).
2. **The app** (`app/`, the fork) gains photo points and the bundle export. It
   keeps its own GeoPDF renderer; the ArcGIS Maps SDK is not used.
3. **The Python publisher** (`publisher/`, using `arcgis` and GDAL) is the
   reference implementation:
   - `pretrip`: GeoPDF or GeoTIFF → web map with a media layer;
   - `maptour`: bundle → web map (pre-trip, or new) → story with a tour block,
     photos as item resources. Built from places by default; `--data-driven`
     (point layer with attachments) as the fallback;
   - `export`: bundle → StoryMapJS, MapLibre storymap (Digital Democracy) and
     Terria configs, plus static GeoJSON and photos.
4. The tour JSON is learned from a tour the owner builds by hand in the builder
   (spike S1). The JSON that tour produces is committed as test fixtures before
   any generator code is written.
5. In-app upload (OAuth 2 PKCE) comes later. It ports the publisher's REST calls
   to Kotlin and must reproduce the Python output fixtures exactly.

## Consequences

- One open format feeds ArcGIS and every open tool, so adding a target means
  writing one exporter.
- The Map Tour depends on an undocumented story JSON schema that Esri can
  change. The spike fixtures plus the owner opening each generated story in the
  builder are the guard.
- The default path needs no publishing privilege. Accounts that have it can use
  the data-driven tour instead.
- GeoTIFF in the app, iOS (moving the parser to Kotlin Multiplatform) and
  in-app upload are deferred.
