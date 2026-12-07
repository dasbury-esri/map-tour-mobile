# Publishing from the phone with Termux

**PathCast now publishes by itself** (2026-12-07): see "Publish from the app" in `docs/using-pathcast.md`. This page
is the fallback that runs the same publisher in Termux.

PathCast records the trip and writes the `.trip.zip`; [Termux](https://termux.dev) runs the publisher on the same
phone and creates the web map and the story in ArcGIS Online. It is a terminal command. The publisher (`publisher/`) is plain Python 3.10 or later with only the standard library, so there is
nothing to build.

**Status:** worked on 2026-12-06, on the owner's GrapheneOS phone (in the owner profile, Python 3.14 in Termux): a
very short walk around the house, then a short walk outside, each published as a story and a web map. It
needed one fix first (the time zone note below). The page was written before that run and was not checked
against a transcript of it, so if a step differs from what you have to do, correct this page.

Moving this into the app itself: `docs/backlog.md` item 8.

## One-time setup

1. Put PathCast and Termux in the **same Android user profile**. On GrapheneOS, apps, storage and Obtainium are
   separate in each profile: a PathCast installed in another profile cannot hand its zip to this Termux. A newly
   installed PathCast starts empty: import the map PDF again.
   - PathCast: Obtainium, set up as in `docs/pathcast-dev-builds.md` (GitHub source, include prereleases).
   - Termux: from F-Droid, or, if that isn't in the profile, from Obtainium with `github.com/termux/termux-app`
     (the arm64 APK). The Play Store build is old.
2. In Termux:
   ```
   pkg update
   pkg install python git
   termux-setup-storage
   git clone https://github.com/dasbury-esri/map-tour-mobile
   ```
   The repository is public, so cloning needs no sign-in. Allow the storage access when Android asks.
3. Check it: `python3 map-tour-mobile/publisher/run.py --help` should list `maptour`, `trip`, `fetch`, `whoami` and `signout`.

To get fixes later: `cd map-tour-mobile`, then `git pull`.

## Each trip

1. In PathCast: ⋮ → **Publish tour…**, untick **Publish to ArcGIS**, keep **Include the map** ticked, and tap
   **Download**. The zip lands in Downloads.
2. In Termux, check it is visible, then publish. Replace `<name>` with the zip's name:
   ```
   cd map-tour-mobile
   ls ~/storage/downloads
   python3 publisher/run.py maptour ~/storage/downloads/<name>.trip.zip --out ~/trip-1 --publish --remember-hours 12
   ```
   - Do not put the `~` inside quotes: the shell then does not expand it, and the publisher reports that the file
     does not exist.
   - Use a new `--out` folder each time (`~/trip-2`, and so on).
   - The first time, it asks for the ArcGIS username and password, and keeps the sign-in for 12 hours.
     `signout` forgets it.
3. It prints "Created web map …", "Created draft story …" and a builder link. Open the link in the phone's
   browser, check the draft, and publish it from the builder.

What the trip needs to make a story: places (points, with or without photos) become the Map Tour; a trip with only
a track gets a story with an empty Map Tour over the track (add places or geotagged photos in the builder). Use
`--web-map-only` to make just the web map. The map's picture under the track is the one in the zip.

## The "Publish in Termux" button (demo step, not yet tried)

After **Publish tour…** with publishing unticked (**Download**), PathCast saves the zip in Downloads and asks what next: **Publish in Termux**, **Share…**
or **Close**. The button asks Termux to run the same command as above on that zip, in a new Termux session, with a
new `~/trips/<name>-<number>` folder each time; you type the ArcGIS username and password there. It is written
from Termux's RUN_COMMAND wiki page and has not been run on a phone, so expect to adjust it. It needs:

1. The Termux setup above, with the repository cloned at `~/map-tour-mobile` (the default folder of `git clone`).
2. In Termux, `allow-external-apps=true` in `~/.termux/termux.properties` (create the file if it is missing, then
   restart Termux):
   ```
   mkdir -p ~/.termux
   echo "allow-external-apps=true" >> ~/.termux/termux.properties
   termux-reload-settings
   ```
3. PathCast's permission to run commands in Termux (the button asks for it the first time; if it does not, open
   PathCast's app info → Permissions).
4. Termux able to read Downloads (`termux-setup-storage`, as above). Whether Termux can read a file that PathCast
   saved was not checked.

## If something goes wrong

- **`unknown time zone 'America/Los_Angeles'` or `No module named 'tzdata'`** (2026-12-06): Termux's Python has no
  time zone database. Versions of the publisher after commit `71e34b1` start without one, so `git pull` fixes it.
  A trip from the app never needs the zone, because its photo times carry an offset. If a command still asks for
  it, run `pip install tzdata` (`pkg install python-pip` first if there is no `pip`) or give `--photo-tz -08:00`.
  `pkg install tzdata` may also work; that was not tried.
- **The file is not found:** run `ls ~/storage/downloads`. If it is empty or missing, run `termux-setup-storage`
  again, and check that Termux and PathCast are in the same profile.
- Any other error: copy the whole message; the publisher prints one line starting `error:`.

## What this does not do

- It needs an ArcGIS account that can create content (a story and a web map), and a username and password
  sign-in. An account that signs in only through an enterprise or social login is not supported yet.
- Nothing is uploaded until the command runs.
- The password is typed into Termux. On a shared device, run `python3 publisher/run.py signout` afterwards.

**Update the publisher in Termux** before using the button with a build newer than `.24`: it passes
`--remove-stops`, which an older copy refuses ("unrecognized arguments").

```
# in Termux on the phone
cd ~/map-tour-mobile && git pull --ff-only
```
