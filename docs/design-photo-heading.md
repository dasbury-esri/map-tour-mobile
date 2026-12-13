# Design note: photo direction and a view cone in the tour

Updated 2026-12-13. Owner: "we need to build the visibility cone, possibly using code from ArcGIS Oriented Imagery".
Built on `feature/view-cone`: way A (EXIF, from Open Camera) and the cone polygons. Not tried on a phone or in a story.

**Oriented Imagery.** The cone uses its names and conventions (CameraHeading, HorizontalFieldOfView, NearDistance,
FarDistance; degrees clockwise from north), from the
[web map specification](https://developers.arcgis.com/web-map-specification/objects/orientedImageryProperties/). No
code is taken: [Esri/oriented-imagery](https://github.com/Esri/oriented-imagery) (Apache 2.0) is for Oriented Imagery
Classic web widgets, and the one widget file looked at had no footprint geometry. A real oriented imagery layer is
created in ArcGIS Pro and viewed with the oriented imagery viewer
([overview](https://doc.esri.com/en/arcgis-pro/latest/help/data/imagery/oriented-imagery-overview.html)); the pages
read do not mention StoryMaps.

## Aim

A place with a photo shows which way the camera faced, as a cone on the tour's map.

## What is known

| Point | How known |
| --- | --- |
| The Map Tour help page lists title, description, media and location for a place; nothing about direction, heading or a cone. | Read 2026-12-13: [Add map tours](https://doc.esri.com/en/arcgis-storymaps/latest/author-and-share/add-map-tours.html). One page only. |
| So the cone would be polygons in the tour's web map, like the track: every cone shows at once, and the current place's cone is not highlighted. | Inferred. Not tried. |
| Since Android 9, apps in the background get no events from continuous sensors; the docs recommend a foreground service. They do not say a service keeps events coming while a camera app is in front, or how the rotation vector sensor is classed. | [Android 9 changes](https://developer.android.com/about/versions/pie/android-9.0-changes-all), [sensors overview](https://developer.android.com/develop/sensors-and-location/sensors/sensors_overview) |
| PathCast's photos are taken by the phone's camera app. The three photo files of 2026-12-12 had no EXIF. | Read from the files and `PhotoRow.kt`. |
| GrapheneOS Camera removes EXIF unless that setting is turned off; one user reported direction fields when it was off. | [Forum](https://discuss.grapheneos.org/d/32406-heavily-stripped-and-corrupt-exif-data-from-camera-app). Not tried. |
| The map compass already corrects magnetic to true north, and assumes a phone held flat. A phone held up to take a picture needs a different axis. | `LocationTracker.kt` |

## Ways to get the direction

| Way | For | Against |
| --- | --- | --- |
| A. EXIF `GPSImgDirection` | Recorded at the shutter; no work on the trail. | Needs "Remove EXIF" turned off; the photo then carries position and time, so PathCast must strip metadata when publishing (backlog 18). May not be written at all. |
| B. PathCast reads the compass while the camera is open | No phone settings. | May get no events; a reading taken on return is wrong if the phone has moved. |
| C. Set by hand: "point the phone at the subject" and tap, or drag a handle on the map | Works with any camera and with picked photos; editable. | A step per photo. |
| D. A camera inside PathCast | Compass at the shutter, reliably. | A large change: a camera screen to build and keep working. |

Suggested: C first, and A when the photo has it. D only if C proves tiresome.

## Data and drawing

- `trip.geojson`: optional `heading` on a point, degrees clockwise from true north. An added field, so the v1 schema
  allows it.
- The publisher draws one polygon per heading into the web map: as wide as the lens (60 degrees if unknown) and 50
  pixels long at the zoom a place opens at (about 100 m at 1:10,000), so it shows past the place's marker.

## To settle first

1. The StoryMaps feature the owner has in mind by "visibility cone", if it is one: a built-in one would replace the
   polygons.
2. A photo taken with "Remove EXIF" off: does it carry `GPSImgDirection`?
3. A polygon added by hand to an existing tour's web map: does the story show it well?
