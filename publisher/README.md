# maptour-publisher

Turns a field trip into an ArcGIS StoryMaps **guided Map Tour**. A trip is a
GPX file (for example a Geo Trail Maps export) plus, optionally, a folder of
photos. Design: `docs/decisions/ADR-002-architecture.md`.

Needs Python 3.10 or newer and nothing else: no `arcgis` package, no pip
installs. On Windows, IANA time-zone names need `pip install tzdata`;
alternatively pass an offset such as `--photo-tz -08:00`.

## Field-to-story workflow

1. **In the field:** record a track and drop a point at each stop in Geo Trail
   Maps (or this fork), and take photos with the phone camera.
2. **Export:** in Geo Trail Maps, export the trip as **GPX**. Copy it, plus the
   trip's photos, to a computer.
3. **Build** (offline, nothing uploaded):

   From the repository root (nothing to install):

   ```sh
   python3 publisher/run.py maptour walk.gpx --photos photos/ --out build-walk/ --title "Seaport walk"
   ```

   - Every GPX waypoint becomes a place. Its name is the title, and its notes
     become paragraphs.
   - Every track and line becomes a red line in a generated web map, which the
     tour uses as its basemap.
   - Photos are matched to the place whose time is closest to when the photo
     was taken, within 15 minutes (`--window`).
   - A photo's clock is read as Pacific time unless the photo records its own
     offset (`--photo-tz`).
   - **A photo that matches no waypoint becomes its own place**, titled
     "Photo HH:MM" (rename it in the builder). It goes at the photo's GPS
     position or, without GPS, where the timed track was when the photo was
     taken. This is how a track-only GPX (no waypoints) still gets places.
     Use `--no-photo-places` to leave such photos out instead.
   - When every place has a time, places are ordered by time.
   - `--smooth-track 30` smooths the drawn track to take out GPS jitter
     (default: no smoothing). The number is meant like the tolerance of
     ArcGIS Pro's Smooth Line (PAEK). On the one track tested, 30 came within
     0.2 m on average of Pro's PAEK 30 m line. Places are never moved by
     smoothing.
   - `--place-scale 10000` (the default, and the builder's own default) is
     the scale each place opens at. It is also the closest the tour's opening
     view zooms in. The opening view fits the whole track and every place, but
     never closer than about 1:10,000. Use a smaller number to allow closer
     views.
   - `--photo-credit "photo: Jane Doe"` sets the attribution on every photo
     that has none in the trip bundle. Alt text and per-photo attribution
     come from the bundle's `trip.geojson` (`alt`, `attribution` on each
     photo). A guided tour has no per-photo caption: write that text in the
     place's description.
   - `--move NAME=LAT,LON` or `--move NAME=@HH:MM` puts a place somewhere
     else. `NAME` is a photo file name, or a place title. `@HH:MM` is where the
     track was at that local time (`--photo-tz`) on the trip's date; the place
     also takes that time, so it moves to its new spot in the tour order.
     Repeat `--move` for more places. Example:
     `--move "IMG_20261128_231927Z.jpg=@14:45"`. You can also drag a place
     in the StoryMaps builder after publishing.
4. **Check or fix photo assignments (optional):**
   - Run `python3 publisher/run.py trip walk.gpx --photos photos/ --out walk-trip/`.
     This writes a **trip bundle** folder (`docs/trip-bundle-v1.md`): the
     photos plus `trip.geojson`, `track.gpx` and `manifest.json`.
     `--out walk.trip.zip` writes the same as one ZIP file, for sharing.
   - Edit `title`, `description` and the `photos` lists in
     `walk-trip/trip.geojson`.
   - Then build from the bundle instead of the GPX:
     `python3 publisher/run.py maptour walk-trip/ --out build-walk/`.
   - `--out trip.geojson` still writes the older single file, which refers to
     the photos where they are.
5. **Publish:** run the same `maptour` command with `--publish`. It:
   - signs in (asking for a username and password, or using `ARCGIS_TOKEN`);
   - creates the web map and a **draft** story, both private;
   - uploads the photos and the story;
   - prints the item IDs (list them in the session log) and the builder URL.
6. **In the builder:**
   - open the printed `…/edit` URL;
   - check the tour;
   - click **Publish**, and share the web map along with the story.

## Signing in

- **Username and password** work for built-in ArcGIS Online accounts, not for
  enterprise or social logins.
- **Saved sign-in:** after you sign in once, the username and the sign-in
  token (not the password) are kept for 24 hours, so later runs ask for
  nothing.
  - The file is `~/.config/map-tour-mobile/signin.json`
    (`%APPDATA%\map-tour-mobile\signin.json` on Windows), readable only by
    you.
  - `--remember-hours N` changes how long the token lasts; `0` saves nothing.
  - `python3 publisher/run.py signout` forgets it.
- **No password prompt at all:** give a command that prints the password, with
  `--password-command "…"` or `ARCGIS_PASSWORD_COMMAND`. For example, a
  KeePassXC or `secret-tool` lookup. The password is used for that sign-in
  and never stored.
- **Token:** alternatively, set `ARCGIS_TOKEN` to a token. With ArcGIS Pro
  signed in, this should print one:
  `python -c "from arcgis.gis import GIS; print(GIS('pro')._con.token)"`
  (UNVERIFIED).
- **Privileges:** only the **create content** privilege is needed; nothing is
  published as a hosted layer.

## What is and isn't verified

- **The story's structure** is checked by the tests against the S1 fixture.
  That is a tour the owner built in the builder:
  `tests/fixtures/s1-guided-tour-2026-12-03/`.
- **The publish sequence** (draft StoryMap item with
  `smdraftresourceid:draft.json`, then resources) is the one the Classic
  Converter app uses in production. The tests run it against a fake server,
  not ArcGIS Online.
- **The web map basemap reference** in the tour matches the S1b fixture,
  captured from the builder.
- **The track web map** stores the track inside the web map as a feature
  collection, so no hosted layer and no publish privilege are needed.
  - Version 0.1.0 left out `layerType`, and Map Viewer could not load the
    layer.
  - Version 0.2.0 matches the property names of feature collections that Map
    Viewer itself saved (`tests/fixtures/mapviewer-feature-collection-shape.json`).
  - It is not yet confirmed in Map Viewer: UNVERIFIED until the next run.
- **Draft story tags:** a new draft story carries the tags every unpublished
  builder draft has (`arcgis-storymaps`, `smstatusdraft`, …). Without them,
  "Open Story" on the item page did nothing.
- **The real check** is opening the first generated story in the builder.
- **Limits:** at most 100 places, and 5 photos per place; extra photos are
  dropped with a warning. JPEG and PNG only.

## Tests

```sh
cd publisher
python3 -m unittest discover -s tests
```

## Prototype: a MapLibre storytelling site

Writes a trip bundle as a static site for [maplibre-storymap](https://github.com/digidem/maplibre-storymap)
(`docs/open-storytelling-tools-review.md`). First seen in a browser 2026-12-07.

```
git clone --depth 1 https://github.com/digidem/maplibre-storymap.git ~/maplibre-storymap-template
python3 publisher/run.py maplibre walk.trip.zip --out ~/maplibre-walk --template ~/maplibre-storymap-template
python3 -m http.server --bind 127.0.0.1 -d ~/maplibre-walk 48123    # then open http://localhost:48123
```

- One opening chapter for the whole walk, then one per place, in time order.
- The map: OpenStreetMap tiles, the field-map picture by its four corners, the track (standing-still wander removed,
  smoothed 30 m), the places. Places are shown at about 1:10,000, like the ArcGIS tour.
- A locator map at the lower right (plain OpenStreetMap, zoom 9, with a box for the main view).
- Photos are full-size copies with their metadata removed (only the orientation stays).
- Before putting the folder on a public host: the picture of a field map may be under copyright, and OpenStreetMap's
  public tiles are for light use only.
