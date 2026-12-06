# ADR-003: A free path first for ArcGIS output

## Status

proposed

## Context

The aim of this project is that anyone can make a Map Tour from a walk without
paid or proprietary services. On 2026-12-05 the owner found how ArcGIS handles a
georeferenced field map (such as a USGS topo):

- A **GeoPDF** can't be a web map layer.
- A **GeoTIFF** can be a layer only through ArcGIS Image for ArcGIS Online, a paid
  extension.
- A **hosted tile layer** (from a tile package) works, but needs publishing
  privileges and the ArcGIS tile tools.
- A **media layer** takes a JPEG or PNG and needs only the privilege to create
  content, the same as a web map or a StoryMap.

The owner's account can publish hosted layers (checked with `whoami`), but most
people's won't, and the project should not depend on that.

## Decision

1. Everything the publisher does by default must work with an account that can
   only create content. Today that is the web map, the track as a feature
   collection, and the story.
2. Anything that needs a higher privilege or a paid extension (a hosted feature
   layer for an editable track, a tile layer) is an opt-in flag, off by default,
   and says what it needs.
3. The field map is shown as a media layer: a JPEG or PNG made from the map's
   PDF, with its corners from the PDF's georeferencing.
4. The open exporters (StoryMapJS, MapLibre storymap, Terria) are first-class
   outputs, not afterthoughts.

## Consequences

- The track stays read-only in Map Viewer by default. Editing it needs the
  opt-in hosted layer.
- The publisher needs GDAL (optional) to turn a PDF into an image with corners.
- Where ArcGIS needs a paid feature, we say so and offer the open route.
