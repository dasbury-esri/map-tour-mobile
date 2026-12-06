# Publishing from the phone (today: with Termux)

The publisher (`publisher/`) is plain Python 3.10 or later and uses only the standard library, so it
runs on an Android phone in [Termux](https://termux.dev) with no build step. The app writes the
`.trip.zip`; Termux publishes it. This is a terminal, not a button in PathCast: the in-app
version (OAuth sign-in and the upload ported to Kotlin) is `docs/backlog.md` item 8.

**Status: not yet tried on a phone.** Nothing here has been run in Termux; the steps follow from what the
publisher needs (Python, network, the zip). Try it before relying on it, and fix this page with what
happens.

## One-time setup

1. Install Termux from F-Droid (the Play Store build is old). On GrapheneOS, give it the Storage
   access it asks for.
2. In Termux:
   ```
   pkg update
   pkg install python git
   termux-setup-storage
   git clone https://github.com/dasbury-esri/map-tour-mobile
   ```
   The repository is public, so cloning needs no sign-in. Later, `git -C map-tour-mobile pull` updates the publisher.
3. Check it: `python3 map-tour-mobile/publisher/run.py --help` should list `maptour`, `trip`, `fetch` and `whoami`.
   - **First run on a phone (2026-12-07): Python 3.14 in Termux has no time zone database**, and the publisher
     stopped at start-up with `No module named 'tzdata'` / `unknown time zone 'America/Los_Angeles'`. It now
     starts without one (commit after `939a8c1`; `git pull` in `map-tour-mobile`). A trip from the app doesn't
     need the zone, because its photo times carry an offset. If a command says it needs one, install it with
     `pip install tzdata` (`pkg install python-pip` first if there is no `pip`); `pkg install tzdata` may also
     work, which is not checked.

## Each trip

1. In PathCast: ⋮ → **Download trip…**, keep **Include the map** ticked, and download. The zip lands in Downloads.
2. In Termux:
   ```
   cd map-tour-mobile
   python3 publisher/run.py maptour ~/storage/downloads/<the trip>.trip.zip --out ~/trip-1 --publish --remember-hours 12
   ```
   - Use a new `--out` folder each time.
   - It asks for the ArcGIS username and password the first time, and keeps the sign-in for 12 hours.
   - Do not put the `~` inside quotes: the shell then does not expand it.
3. It prints "Created web map …" and a builder link. Open the link in the phone's browser, check the draft,
   and Publish.

## What this does not do

- It still needs an ArcGIS account that can create content (a StoryMap and a web map).
- Photos taken in the app travel in the zip; nothing is uploaded until the command runs.
- The password is typed into Termux. For a shared device, use `signout` afterwards.
