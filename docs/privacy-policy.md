# PathCast privacy policy

Effective 13 December 2026. Applies to the PathCast development builds.

PathCast is an independent fork of [Geo Trail Maps](https://github.com/dnkextra/geo-trail-maps). It is not an Esri
product. It has no PathCast account, analytics, advertising or crash reporting, and its developer receives no data
from the app. Data leaves your phone only in the ways listed here.

## Location

PathCast uses your location to show where you are on a map; when you record, to build a track; while you navigate,
to find you a new way when you leave the route and to tell you when you reach a stop; and while alerts are on, to
tell you when you reach or leave the places you chose. Recording, navigation and alerts go on in the background until
you pause or stop them, or until no alert is left to check, with a notification if you allow notifications. Alerts are
off until you turn them on. Set to **Always on**, they use your location in the background without any recording.
While navigating or while alerts are on, the phone's motion sensor, if it has one, may be used to notice that you
have started moving, so that GPS is used less. Location is processed on your phone.

With each recorded track the app also keeps every position GPS reported while recording, including those left out of
the track, with their accuracy, speed, bearing, arrival time, and which positioning source and satellites they came
from. After you delete a track, these are removed the next time you start recording, once that track has recorded
nothing for a day.

## What is stored on your phone

Maps, tracks, places, photos, settings, alerts (and whether you were last at each alert's place), the route you are
navigating and your progress along it, and lists of the last 50 navigation events and the last 50 alert events, with
their times and places, are kept in the app's private storage. They stay until you delete or replace them in the app,
or uninstall it. Also:

- A photo you take from PathCast is copied to your gallery (`Pictures/PathCast`).
- Files you export or download, including trip files (`.trip.zip`), are saved to your Downloads folder. A trip file
  can hold your places and notes, the track with its times, your photos as they are (with any location and camera
  data in them), and the map's PDF.

## Backups and moving to a new phone

- **Android cloud backup** is off until you turn it on in Settings (and it also needs backup to be on in your phone's
  settings). It then usually goes to your Google account. It leaves out map files, photos, and the route you are
  navigating with its recent events. Raw GPS positions go in only as far as Android's size limit allows, newest
  first. If you have signed in to ArcGIS, it includes your portal address, username and the encrypted renewal token.
- **Copying straight to a new phone** (Android device-to-device transfer) takes the same data with map files and
  photos as well, whether or not cloud backup is on. It leaves out the route you are navigating and its recent events.
- **Back up to a folder** is off until you choose a folder. Your features (with their names, notes and photo
  credits), recorded tracks with their raw GPS positions (once each track is stopped), alerts, each map's name and
  placement, and settings are then copied to that folder whenever they change. Anyone or any app that can read the
  folder, including an app that syncs it elsewhere, can read them. Map files, photos, the ArcGIS sign-in, the route
  you are navigating and recent events are not copied. Turning it off stops the copying and leaves the files there.

## Background map tiles

When a background map is shown and the phone is online, PathCast downloads tiles from the provider you chose:

- OpenStreetMap: `tile.openstreetmap.org`, run by the OpenStreetMap Foundation
  ([privacy policy](https://osmfoundation.org/wiki/Privacy_Policy))
- Satellite: `tiles.maps.eox.at`, run by EOX IT Services GmbH
- A map source you added in Settings: the server in the address you entered

Each request reveals your IP address and the area you are viewing, which is near you when the map follows your
position. The provider's own policy applies. To stop tile requests, set "Background for new maps" to None in
Settings, and set None under Layers on any map that already shows one.

## Finding and downloading topo maps (only when you ask)

Under **Import maps → USGS topo maps** or **Forest Service topo maps**, searching sends the place you chose (where you
are, or coordinates you typed), rounded to about 1 km:

- USGS: to `tnmaccess.nationalmap.gov`, run by the U.S. Geological Survey
  ([privacy policies](https://www.usgs.gov/information-policies-and-instructions/privacy-policies));
- Forest Service: to the USDA Forest Service's map index on `services1.arcgis.com` (ArcGIS Online, run by Esri;
  [Esri's privacy statement](https://www.esri.com/en-us/privacy/overview)).

Downloading a map fetches the file from the publisher's server (currently `prd-tnm.s3.amazonaws.com`, Amazon storage
used by USGS, or `data.fs.usda.gov`) using Android's download service. Each server sees your IP address; the file
requested shows which area you chose. No account is used.

## Signing in to ArcGIS (optional)

Signing in opens ArcGIS's own page in your browser. PathCast never sees your password. It keeps, on your phone:
the portal address, your username, and a renewal token, encrypted with a key held by Android. A backup or transfer
(see above) can include the encrypted token, but not the key needed to read it. **Sign out** deletes these from the phone; it does
not cancel the token on the server.

While you are signed in, PathCast also reads your name from your ArcGIS profile and credits photos you take in the
app with it ("Photo: your name"; your username if the profile has no name). The credit is shown with the photo and
goes wherever the photo goes, including a story you make public. You can edit it on each photo, or turn this off
under **Settings → ArcGIS**. Photos picked from the gallery are given no credit.

## Publishing to ArcGIS (only when you ask)

When you publish, PathCast sends the following to the ArcGIS portal you signed in to (ArcGIS Online unless you
chose another), over HTTPS:

- the trip's title;
- each place's name, description and position;
- for a photo that records the camera's direction, a cone on the web map showing which way it was facing;
- the places' photos **as they are**, with their alt text and credit. If a photo file contains location, date or
  camera details, those are uploaded with it;
- the track's line (smoothed, if that option is on), without the time of each point, and its name. The name PathCast
  gives a recording is its date and start time, so unless you rename the track, that is sent (it also goes into the
  web map);
- the picture of the field map, if you included the map. The map's PDF is not uploaded;
- your sign-in token, to authorise the upload.

PathCast creates the story and web map **private to your account** and never changes their sharing. If you share or
publish them, everyone you share them with can see that content, including where you walked and anything inside the
photo files. Cancelling a publish stops further uploads but does not delete what was already created. To delete
anything, use your ArcGIS account. Esri's handling of your account and content is covered by
[Esri's privacy statement](https://www.esri.com/en-us/privacy/overview) or by your organisation's rules.

## Publishing with Termux (optional)

If you use **Publish in Termux instead**, the trip file is handed to the publisher running in the Termux app on your
phone. It asks for your ArcGIS sign-in there and, from PathCast's button, remembers a token for 12 hours in Termux's
storage.

## Exporting and sharing

When you export or share, PathCast hands the file to the app or place you choose. What happens next is up to you and
that app.

## Questions and changes

Raise questions at <https://github.com/dasbury-esri/map-tour-mobile/issues>. Changes to this policy are made in this
file, and its history is in the repository.
