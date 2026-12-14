# Using PathCast in the field

Where things are in the app (the dev builds, `docs/pathcast-dev-builds.md`).
Written from the owner's field tests; if a screen has moved, fix it here.

## Before the walk

- **No map yet, in the United States?** On My Maps tap **Import maps**, then **USGS topo maps** or **Forest Service
  topo maps** (National Forest lands only). Tap **Find maps where I am** (or type coordinates) and **Download** the
  quad you want: the first one listed is the one the place is on. USGS files are roughly 20 to 55 MB; the Forest
  Service files tried were 2 to 4 MB. A download carries on with the app in the background; the map appears under My Maps when it is done
  (if the app was closed by then, when you next open it).
- Import the map PDF. A GeoPDF with location information shows your position.
  Maps on NAD27 (USGS TopoView historical maps, and NAD27 geographic, UTM or ISO GeoPDFs) are
  shifted to GPS coordinates when they are in the continental United States. Elsewhere, and for other
  older datums, the app shows an older-datum warning and your position is off by tens of metres.
- Start recording a track (the record button on the map).
- **Name the trip:** tap the map's name at the top, or ⋮ → **Name this tour…**. The name shows under the
  map's name and is the default title for Publish tour… and the story.

## On the walk

- **Add a place:** **+ Add → Point**, or **+ Add → Photo** (opens the camera, makes a point
  at your position, and drops the point again if you cancel without a photo or text).
- **Compass direction in photos:** Android opens only the built-in camera for another app unless that app names one,
  so install **Open Camera**, turn on its **Store compass direction** setting, and in PathCast turn on **Settings →
  Camera → Take photos with Open Camera**. Those photos keep what Open Camera saved, location included, when you
  publish them.
- **Photo credit** (from the build after `.24`): a photo you take in PathCast is credited "Photo: your ArcGIS name"
  while you're signed in (switch it off under **Settings → ArcGIS**). Gallery photos get no credit: type the right one.
- A place's **name** is its title in the tour and its **description** its text.
  Up to 5 photos per place; add a credit and alt text under each.
- **Marker style** (colour, icon) matters only on this map, not in a tour, so it is folded
  away: tap "Marker style (this map only)…" to open it.

## After the walk

- **Trim the track:** open the track's sheet and tap **Trim**, next to Download and
  Continue recording. (Tap the track on the map, or open it from the Tracks screen.) It is
  there only for a finished track, not while recording.
  - Drag the two handles; the green dot is the new start and the red dot the new end.
    ◀ ▶ move an end one point at a time. The sketch shows what stays and what goes.
  - Trim asks to confirm, then deletes the rest of the track. There is no undo, so
    download the trip first if you might want the whole walk.
  - Moving time and total climb are dropped (they belong to the whole walk).
  - **Undo trim:** the track keeps the whole walk as it was. Open the track's sheet again and tap **Undo
    trim (+N points)**: the cut parts come back, with their times, the moving time and the climb. Trimming
    again still undoes to the original. Downloads and the published trip use only the kept part. Undo goes
    away if you continue recording that track afterwards (the new points would be lost).
- **Tracks are easier to see** (from the build after `.25`): drawn 90% solid unless you set the
  opacity yourself, at the width chosen under **Settings → Track line width**: Narrow (4 dp), Medium (6), Wide (9, the default) or any
  width from 2 to 14 on the slider. A
  selected line always shows solid, with a halo; its opacity applies once it is no longer selected.
- **True colors in dark mode** (from the build after `.28`): with the phone's expanded dark theme on, earlier builds
  showed the map screen with light and dark swapped (a yellow line looked dark brown).
- **Publish tour…:** the map's ⋮ menu (called "Download trip…" up to `.24`). Choose what to include; keep **Include the map** ticked to
  carry the map's PDF and a picture of the part of the map around your trip.
  - The picture is what a web map can show under the track (it takes only a JPEG or PNG). It
    covers your places and tracks with a wide margin (your walk fills the middle quarter), at least
    about 11 inches of paper across (about 6.8 km on a 1:24,000 map), so a short walk on a large
    map gets a sharp picture. A walk that spans the map gets the whole page at about 9 m a pixel
    on a map 30 km wide, which is soft. (The margin was twice as tight until the build after `.12`.)
  - **Around the trip or the whole map:** under **Include the map**, choose the picture. *Around the
    trip* (the default) is sharp but shows only the area near your route. *Whole map* shows all of it,
    but softer, because the same number of pixels cover more ground. If the first is too tight,
    download and publish again with the second.
  - Left out, with a message, for a map on an older datum or if the PDF can't be drawn.
- **Direction cones:** a photo that records which way the camera faced gets a cone on the tour's map, from the place's pin,
  about 100 m long at the zoom a place opens at. All cones show at once. They are drawn in the web map that publishing creates, so not when you
  give an existing web map.
- **Publish from the app:** sign in once under **Settings → ArcGIS → Sign in** (your browser opens; PathCast never
  sees your password). Then **Publish tour…** has **Publish to ArcGIS** already ticked; tick **Also save a copy to
  Downloads** if you want the file too. Untick publishing to only download it (then **Tour saved** offers publishing). It makes a private draft story and a web map.
  - From the build after `.24`: **Cancel**, in the progress dialog or its notification, stops further uploads. Anything
    already created is listed so you can delete it in your ArcGIS account. What gets sent: `docs/privacy-policy.md`.
  - From the build after `.23`: you can switch apps or lock the phone while it runs, and a notification says when it is
    done (allow notifications when asked).
  - **Tidy the track** (on by default; wander removal from the build after `.24`) evens out GPS jitter in the web map's line and takes
    out the wander made while you stood still (15 m, 45 seconds); places and the downloaded file keep the GPS positions.
  - A failed or cancelled publish offers **Save a copy**.
  - The StoryMaps builder needs a bigger screen than a phone, so on a phone the result offers **Share link…** and
    **Copy link**: finish the story on a computer, signed in with the same account.
  - With no places, the story's Map Tour is empty over your track and map picture; add places or geotagged photos in
    the builder.
- Or publish with the publisher on a computer or in Termux (`publisher/README.md`,
  `docs/publish-from-the-phone.md`): `python3 publisher/run.py maptour <the .trip.zip> --out <new folder> --publish`;
  `--web-map-only` makes just the web map.
