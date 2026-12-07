"""Command line: `maptour-publisher trip ...` and `maptour-publisher maptour ...`.

trip     GPX (+ photos) -> editable trip.geojson, so photo assignments can be checked
         and corrected by hand before publishing.
maptour  GPX or trip.geojson (+ photos) -> a build folder (draft.json, webmap.json,
         photos, build.json). With --publish it also creates the items in ArcGIS
         Online: the track web map, then a draft StoryMap with the photos and
         draft.json as resources. Open the printed builder URL to review and publish.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

from . import __version__, credentials
from . import maplibre
from .arcgis_rest import DEFAULT_PORTAL, ArcGISClient, ArcGISError
from .story import WEBMAP_ITEM_PLACEHOLDER, build_story, build_track_webmap
from .bundle import BundleError, is_bundle, load_bundle, write_bundle
from .mapimage import check as check_map_image, from_world_file, resource_name
from .trip import (add_photo_places, attach_photos_by_time, list_photos, load_trip, move_place,
                   parse_window_time, trim_trip, write_trip_geojson)

DEFAULT_TZ = "America/Los_Angeles"

# What an unpublished builder draft carries (20 of 20 public drafts sampled 2026-12-03 had
# arcgis-storymaps, smstatusdraft, smversiondraft, StoryMap, Web Application). Without them the
# item page's "Open Story" did nothing. The version is the builder's, from the S1 fixture.
STORY_DRAFT_KEYWORDS = ["arcgis-storymaps", "StoryMap", "Web Application", "smstatusdraft",
                        "smversiondraft:26.47.1423", "smdraftresourceid:draft.json"]


def _tz(value: str) -> tzinfo:
    """An IANA zone name, or a fixed offset written +HH:MM / -HH:MM."""
    if value and value[0] in "+-" and len(value) == 6 and value[3] == ":":
        sign = -1 if value[0] == "-" else 1
        return timezone(sign * timedelta(hours=int(value[1:3]), minutes=int(value[4:6])))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(value)
    except Exception as e:  # ZoneInfoNotFoundError, or no tz database (Windows without tzdata)
        raise argparse.ArgumentTypeError(
            f"unknown time zone {value!r} ({e}); use an offset like -08:00, or `pip install tzdata`")


class _MissingZone(tzinfo):
    """The default zone when the machine has no time zone database (Termux, Windows without tzdata).

    Most trips never need it: the app writes photo times with an offset. It fails, with a message, only if a
    photo or a time on the command line has no offset and so needs the zone.
    """

    def __init__(self, name: str):
        self.name = name

    def _fail(self):
        raise ValueError(f"this machine has no time zone database for {self.name!r} (needed for a time with "
                         "no offset): run `pip install tzdata` (Termux: `pkg install tzdata`), or give "
                         "--photo-tz as an offset such as -08:00")

    def utcoffset(self, dt):
        self._fail()

    def dst(self, dt):
        self._fail()

    def tzname(self, dt):
        self._fail()


def _default_tz() -> tzinfo:
    try:
        return _tz(DEFAULT_TZ)
    except argparse.ArgumentTypeError:
        return _MissingZone(DEFAULT_TZ)


def _load_and_match(args) -> tuple:
    args.bundle_manifest = {}
    args.bundle_map_pdf = None
    args.map_image = None
    if args.trip.exists() and is_bundle(args.trip):
        b = load_bundle(args.trip)
        trip, args.bundle_manifest, args.bundle_map_pdf = b.trip, b.manifest, b.map_pdf
        args.map_image = b.map_image
        for w in b.warnings:
            print(f"warning: {w}", file=sys.stderr)
    else:
        trip = load_trip(args.trip)
    if args.map_image_file:
        args.map_image = from_world_file(args.map_image_file)
        check_map_image(args.map_image)
        print(f"Using {args.map_image_file.name} ({args.map_image.width}x{args.map_image.height} px) as the field map, "
              f"placed by its world file")
    if args.start or args.end:
        start = parse_window_time(trip, args.start, args.photo_tz, end=False) if args.start else None
        end = parse_window_time(trip, args.end, args.photo_tz, end=True) if args.end else None
        if start and end and end < start:
            raise ValueError(f"--to {args.end} is before --from {args.start}")
        for note in trim_trip(trip, start, end, args.photo_tz):
            print(note, file=sys.stderr if note.startswith("warning:") else sys.stdout, flush=True)
        if not trip.places and not trip.lines:
            raise ValueError("nothing is left between --from and --to")
    matches = []
    if args.photos:
        matches = attach_photos_by_time(trip, list_photos(args.photos), args.photo_tz,
                                        timedelta(minutes=args.window))
        if not args.no_photo_places:
            add_photo_places(trip, matches, args.photo_tz, timedelta(minutes=args.window))
    for spec in args.move or []:
        print(move_place(trip, spec, args.photo_tz))
    return trip, matches


def _print_matches(matches) -> None:
    if not matches:
        return
    print("Photos:")
    for m in matches:
        where = f"-> {m.place.title}" if m.place else "-> NOT USED"
        print(f"  {m.photo.name} {where} ({m.reason})")


def cmd_trip(args) -> int:
    trip, matches = _load_and_match(args)
    _print_matches(matches)
    if args.out.suffix.lower() == ".geojson":
        write_trip_geojson(trip, args.out)
        print(f"Wrote {args.out}: {len(trip.places)} places, {len(trip.lines)} lines. "
              f"Edit titles, descriptions and photo lists there, then run `maptour` on it.")
        return 0
    try:
        warnings = write_bundle(trip, args.out, title=args.title,
                                webmap_item_id=args.webmap or args.bundle_manifest.get("webmap_item_id"),
                                map_info=args.bundle_manifest.get("map"), map_pdf=args.bundle_map_pdf,
                                map_image=args.map_image)
    except BundleError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    n_ph = sum(len(p.photos) for p in trip.places)
    print(f"Wrote trip bundle {args.out}: {len(trip.places)} places, {len(trip.lines)} lines, {n_ph} photos.")
    return 0


def cmd_maplibre(args) -> int:
    if not (args.trip.exists() and is_bundle(args.trip)):
        raise ValueError(f"{args.trip}: expected a .trip.zip or trip bundle folder")
    bundle = load_bundle(args.trip)
    for w in bundle.warnings:
        print(f"warning: {w}", file=sys.stderr)
    for note in maplibre.export(bundle, args.out, args.template, args.smooth_track):
        print(f"note: {note}")
    print(f"Wrote {args.out}. To look at it: python3 -m http.server --bind 127.0.0.1 -d {args.out} 48123, then http://localhost:48123")
    return 0


def cmd_maptour(args) -> int:
    trip, matches = _load_and_match(args)
    webmap = args.webmap or args.bundle_manifest.get("webmap_item_id")
    if webmap and not args.webmap:
        print(f"Using the trip bundle's pre-trip web map {webmap} as the basemap")
        args.webmap = webmap
    if not trip.places:
        if args.web_map_only:
            if not trip.lines or webmap:
                print("error: --web-map-only needs a track and no --webmap.", file=sys.stderr)
                return 2
            return _cmd_webmap_only(args, trip)
        if not trip.lines and not webmap:
            print("error: the trip has no places and no track, so there is nothing to show. "
                  "Add a point or record a track in the app, or give a GPX with either.", file=sys.stderr)
            return 2
        print("The trip has no places: the story's Map Tour will have none, over the track, "
              "for you to add places or geotagged photos in the builder.")
    build = build_story(trip, title=args.title, byline=args.byline, webmap_item_id=webmap,
                        include_track_webmap=not args.no_track, smooth_m=args.smooth_track, remove_stops=args.remove_stops,
                        place_scale=args.place_scale, photo_credit=args.photo_credit,
                        map_image=None if args.no_map_image else args.map_image,
                        allow_empty_tour=True)
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        print(f"error: {out} exists and is not empty. Each run needs a new, empty --out folder "
              f"(a past build keeps its record of created items in published.json).", file=sys.stderr)
        return 2
    (out / "photos").mkdir(parents=True, exist_ok=True)
    for src, res_name in build.uploads:
        shutil.copy2(src, out / "photos" / res_name)
    for src, res_name in build.webmap_media:
        (out / "webmap-media").mkdir(exist_ok=True)
        shutil.copy2(src, out / "webmap-media" / res_name)
    (out / "draft.json").write_text(json.dumps(build.draft, ensure_ascii=False, indent=1), encoding="utf-8")
    if build.webmap:
        (out / "webmap.json").write_text(json.dumps(build.webmap, ensure_ascii=False, indent=1), encoding="utf-8")
    title = build.draft["nodes"][build.draft["nodes"][build.draft["root"]]["children"][0]]["data"]["title"]
    manifest = {
        "title": title,
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "publisher_version": __version__,
        "source": str(Path(args.trip).name),
        "places": len(trip.places),
        "lines": len(trip.lines),
        "uploads": [{"source": str(s), "resource": r} for s, r in build.uploads],
        "photo_matches": [{"photo": m.photo.name, "place": m.place.title if m.place else None,
                           "reason": m.reason} for m in matches],
        "warnings": build.warnings,
        "basemap_webmap": args.webmap or ("generated" if build.webmap else None),
        "track_smoothing_m": args.smooth_track or None,
        "track_stops_removed": args.remove_stops,
        "moves": args.move or [],
    }
    (out / "build.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    _print_matches(matches)
    for w in build.warnings:
        print(f"warning: {w}")
    print(f"Built {out}: {len(trip.places)} places, {len(build.uploads)} photos, "
          f"track web map: {'yes' if build.webmap else 'no'}.")
    if not args.publish:
        print("Nothing was uploaded. Add --publish to create the items in ArcGIS Online.")
        return 0
    return _publish(out, title, args)


def _cmd_webmap_only(args, trip) -> int:
    """A trip with a track but no places: the web map (track, and the field map picture) with no story."""
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        print(f"error: {out} exists and is not empty. Each run needs a new, empty --out folder.", file=sys.stderr)
        return 2
    title = args.title or trip.title or "Trip"
    image = None if args.no_map_image else args.map_image
    wm = build_track_webmap(trip, title=f"{title} — track", smooth_m=args.smooth_track, remove_stops=args.remove_stops,
                            min_scale=args.place_scale, map_image=image)
    out.mkdir(parents=True, exist_ok=True)
    if image is not None:
        (out / "webmap-media").mkdir()
        shutil.copy2(image.path, out / "webmap-media" / resource_name(image))
    (out / "webmap.json").write_text(json.dumps(wm, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "build.json").write_text(json.dumps({
        "title": title, "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "publisher_version": __version__, "source": str(Path(args.trip).name), "places": 0,
        "lines": len(trip.lines), "web_map_only": True}, indent=1), encoding="utf-8")
    print(f"Built {out}: no places, so only the web map (track{' and field map picture' if image else ''}); no story.")
    if not args.publish:
        print("Nothing was uploaded. Add --publish to create the web map in ArcGIS Online.")
        return 0
    return _publish(out, title, args)


def _client(args) -> ArcGISClient:
    token = os.environ.get("ARCGIS_TOKEN")
    if token:
        return ArcGISClient(token, args.portal)
    remember_h = args.remember_hours
    saved = credentials.remembered(args.portal) if remember_h > 0 else {}
    username = args.username or saved.get("username")
    if saved.get("token") and username == saved.get("username"):
        client = ArcGISClient(saved["token"], args.portal)
        try:
            if client.username == username:
                print(f"Using the saved sign-in for {username} (until "
                      f"{datetime.fromtimestamp(saved['expires'] / 1000).astimezone():%Y-%m-%d %H:%M %Z})")
                return client
        except ArcGISError:
            pass  # revoked or otherwise unusable: sign in again
    username = username or input("ArcGIS username: ").strip()
    command = args.password_command or os.environ.get("ARCGIS_PASSWORD_COMMAND")
    password = credentials.password_from_command(command) if command \
        else getpass.getpass(f"Password for {username}: ")
    client = ArcGISClient.sign_in(username, password, args.portal,
                                  expiration_minutes=max(int(remember_h * 60), 120))
    if remember_h > 0:
        path = credentials.remember(args.portal, username, client.token, client.expires)
        print(f"Saved the sign-in (username and token, not the password) to {path}")
    return client


SAFE_RESOURCE = re.compile(r"^[\w][\w .()+-]*(/[\w][\w .()+-]*)*$")


def cmd_fetch(args) -> int:
    """Save an item's properties, JSON data and resources, to study how ArcGIS stores something
    the owner made by hand in the builder or Map Viewer (the way the Map Tour fixtures were made)."""
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        print(f"error: {out} exists and is not empty. Use a new folder.", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    try:
        client = _client(args)
        info = client.item_info(args.item)
        (out / "item.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            data = client.item_data(args.item)
        except ArcGISError as e:
            data = None
            print(f"note: no data: {e}")
        if data is not None:
            try:
                (out / "data.json").write_text(json.dumps(json.loads(data), ensure_ascii=False, indent=1), encoding="utf-8")
            except ValueError:
                (out / "data.bin").write_bytes(data)
        names = client.item_resource_names(args.item)
        for name in names:
            if not SAFE_RESOURCE.match(name) or ".." in name.split("/"):
                print(f"warning: skipped resource with an unusual name: {name!r}", file=sys.stderr)
                continue
            target = out / "resources" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(client.item_resource(args.item, name))
    except ArcGISError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"Saved item {args.item} ('{info.get('title')}', {info.get('type')}) to {out}: "
          f"{'data, ' if data is not None else ''}{len(names)} resource(s).")
    return 0


# portal privilege -> what it allows, for `whoami`
PRIVILEGES = [
    ("portal:user:createItem", "create content (web maps, StoryMaps)"),
    ("portal:publisher:publishFeatures", "publish hosted feature layers (editable layers)"),
    ("portal:publisher:publishTiles", "publish hosted tile layers"),
]


def cmd_whoami(args) -> int:
    try:
        client = _client(args)
        info = client.user_info()
    except ArcGISError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if not info.get("username"):
        print("error: this token does not belong to a signed-in user, so it cannot create anything. An app token "
              "(from an app's client credentials) looks like this; so does a token the portal no longer accepts. "
              "Use a user sign-in.", file=sys.stderr)
        return 1
    print(f"Signed in as {info.get('username')} at {client.portal}")
    print(f"  role: {info.get('role') or 'unknown'}   user type: {info.get('userTypeId') or info.get('userType') or 'unknown'}")
    privs = info.get("privileges")
    if not isinstance(privs, list):
        print("  privileges: the portal did not list them, so this can't say what the account may do")
        return 0
    for key, label in PRIVILEGES:
        print(f"  {'yes' if key in privs else 'NO '}  {label}   [{key}]")
    return 0


def cmd_signout(args) -> int:
    removed = credentials.forget(None if args.all else args.portal)
    print("Forgot the saved sign-in." if removed else "No saved sign-in to forget.")
    return 0


def _publish(out: Path, title: str, args) -> int:
    created: list[tuple[str, str, str]] = []  # (type, id, title)
    try:
        client = _client(args)
        print(f"Signed in as {client.username} at {client.portal}")
        draft_path = out / "draft.json"
        draft_text = draft_path.read_text(encoding="utf-8") if draft_path.exists() else None  # None: web map only
        webmap_path = out / "webmap.json"
        if webmap_path.exists():
            wm = json.loads(webmap_path.read_text(encoding="utf-8"))
            wm_id = client.add_item(
                title=wm["title"], item_type="Web Map",
                type_keywords=["ArcGIS Online", "Explorer Web Map", "Map", "Online Map", "Web Map"],
                tags=["map-tour-mobile"], snippet="Track for a Map Tour built by map-tour-mobile",
                text=json.dumps(wm["data"]), extent=tuple(wm["extent_lonlat"]))
            created.append(("Web Map", wm_id, wm["title"]))
            print(f"Created web map {wm_id}")
            media = sorted((out / "webmap-media").iterdir()) if (out / "webmap-media").is_dir() else []
            for i, m in enumerate(media, 1):
                client.add_resource(wm_id, m.name, m.read_bytes(), prefix="media")
                print(f"  uploaded map image {i}/{len(media)}")
            if draft_text is not None:
                draft_text = draft_text.replace(WEBMAP_ITEM_PLACEHOLDER, wm_id)
        if draft_text is None:
            _write_published(out, args.portal, created, complete=True)
            print("\nItems created (list these in the session log):")
            for t, i, n in created:
                print(f"  {t:9} {i}  '{n}'  {args.portal}/home/item.html?id={i}  private")
            print(f"\nOpen the web map:\n  {args.portal}/home/webmap/viewer.html?webmap={created[-1][1]}")
            return 0
        story_id = client.add_item(
            title=title, item_type="StoryMap", type_keywords=STORY_DRAFT_KEYWORDS,
            tags=["map-tour-mobile"], snippet="Map Tour built by map-tour-mobile")
        created.append(("StoryMap", story_id, title))
        print(f"Created draft story {story_id}")
        photos = sorted((out / "photos").iterdir())
        for i, p in enumerate(photos, 1):
            client.add_resource_file(story_id, p.name, p)
            print(f"  uploaded photo {i}/{len(photos)}")
        client.add_resource(story_id, "draft.json", draft_text.encode("utf-8"), "application/json")
        print("  uploaded draft.json")
    except (ArcGISError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        if created:
            print("Items created before the error (delete them or re-run into a new folder):", file=sys.stderr)
            for t, i, n in created:
                print(f"  {t} {i} '{n}'", file=sys.stderr)
        _write_published(out, args.portal, created, complete=False)
        return 1
    _write_published(out, args.portal, created, complete=True)
    print("\nItems created (list these in the session log):")
    for t, i, n in created:
        print(f"  {t:9} {i}  '{n}'  {args.portal}/home/item.html?id={i}  private")
    print(f"\nOpen the draft in the builder, check it, then Publish:\n  "
          f"https://storymaps.arcgis.com/stories/{story_id}/edit")
    return 0


def _write_published(out: Path, portal: str, created, complete: bool) -> None:
    rec = {"complete": complete, "portal": portal,
           "items": [{"type": t, "id": i, "title": n} for t, i, n in created]}
    (out / "published.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="maptour-publisher", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("trip", type=Path, help="GPX file (e.g. a Geo Trail Maps export), trip.geojson, "
                                                "or a trip bundle (.trip.zip or folder)")
        sp.add_argument("--photos", type=Path, help="folder of JPEG/PNG photos to match to places by time")
        sp.add_argument("--photo-tz", type=_tz, default=_default_tz(),
                        help=f"time zone of photo clocks when the photo has no offset (default {DEFAULT_TZ})")
        sp.add_argument("--window", type=float, default=15,
                        help="max minutes between a photo and its place's time (default 15)")
        sp.add_argument("--move", action="append", metavar="NAME=LAT,LON|NAME=@HH:MM",
                        help="move the place with this photo file name (or title) to LAT,LON, or to where "
                             "the track was at a local time; repeatable")
        sp.add_argument("--from", dest="start", metavar="TIME",
                        help="leave out places and track before this local time: HH:MM, YYYY-MM-DD or "
                             "YYYY-MM-DDTHH:MM (in --photo-tz)")
        sp.add_argument("--to", dest="end", metavar="TIME",
                        help="leave out places and track after this local time (same forms as --from)")
        sp.add_argument("--map-image", dest="map_image_file", type=Path, metavar="FILE",
                        help="a JPEG or PNG of the field map with a world file beside it (.wld/.jgw/.pgw, in "
                             "degrees of longitude and latitude), shown under the track in the web map")
        sp.add_argument("--web-map-only", action="store_true",
                        help="with no places, make only the web map (track and map picture), no story. "
                             "Without it, a trip with no places gets a story whose Map Tour is empty, to fill in the builder.")
        sp.add_argument("--empty-tour", action="store_true", help=argparse.SUPPRESS)  # the old name of what is now the default
        sp.add_argument("--no-photo-places", action="store_true",
                        help="leave out photos that match no waypoint, instead of making each its own place")

    sp = sub.add_parser("trip", help="write a trip bundle (folder or .trip.zip) or an editable trip.geojson")
    common(sp)
    sp.add_argument("--out", type=Path, required=True,
                    help="new trip bundle: a folder, or a file ending .trip.zip; "
                         "or a .geojson file for the older single-file form")
    sp.add_argument("--title", help="trip title for the bundle manifest (default: the trip name)")
    sp.add_argument("--webmap", help="pre-trip web map item id to record in the bundle manifest")
    sp.set_defaults(func=cmd_trip)

    sp = sub.add_parser("maplibre", help="prototype: write a trip bundle as a MapLibre storytelling site")
    sp.add_argument("trip", type=Path, help="a .trip.zip or trip bundle folder")
    sp.add_argument("--out", type=Path, required=True, help="new, empty folder")
    sp.add_argument("--template", type=Path, help="a clone of digidem/maplibre-storymap, to copy its page into --out")
    sp.add_argument("--smooth-track", type=float, default=30, metavar="METRES",
                    help="smooth the drawn GPS track and remove wander where you stood still (default 30; 0 for neither)")
    sp.set_defaults(func=cmd_maplibre)

    sp = sub.add_parser("maptour", help="build (and with --publish, create) a guided Map Tour")
    common(sp)
    sp.add_argument("--out", type=Path, required=True, help="new, empty build folder")
    sp.add_argument("--title", help="story title (default: the trip name)")
    sp.add_argument("--byline", default="", help="story byline")
    sp.add_argument("--webmap", help="item id of an existing web map to use as the tour basemap")
    sp.add_argument("--no-track", action="store_true", help="do not generate a track web map")
    sp.add_argument("--smooth-track", type=float, default=0, metavar="METRES",
                    help="smooth the drawn track over this many metres (e.g. 30); default: no smoothing")
    sp.add_argument("--remove-stops", action="store_true",
                    help="take the GPS wander made while standing still out of the drawn track (uses point times)")
    sp.add_argument("--photo-credit", default="", metavar="TEXT",
                    help='attribution for every photo that has none in the trip bundle, '
                         'e.g. "photo: Jane Doe"')
    sp.add_argument("--place-scale", type=int, default=10000, metavar="SCALE",
                    help="scale each place opens at, and the closest the opening view zooms in "
                         "(default 10000 = 1:10,000, the builder's own default)")
    sp.add_argument("--no-map-image", action="store_true",
                    help="leave the field map picture (from the bundle or --map-image) out of the web map")
    sp.add_argument("--publish", action="store_true", help="create the items in ArcGIS Online")
    sp.add_argument("--portal", default=DEFAULT_PORTAL, help=f"portal URL (default {DEFAULT_PORTAL})")
    sp.add_argument("--username", help="ArcGIS username (ignored when ARCGIS_TOKEN is set)")
    sp.add_argument("--remember-hours", type=float, default=24, metavar="HOURS",
                    help="keep the sign-in token this long so later runs need no password "
                         "(default 24; 0 = do not save anything)")
    sp.add_argument("--password-command", metavar="CMD",
                    help="command that prints the password, instead of a prompt "
                         "(or set ARCGIS_PASSWORD_COMMAND)")
    sp.set_defaults(func=cmd_maptour)

    def signin_options(sp):
        sp.add_argument("--portal", default=DEFAULT_PORTAL, help=f"portal URL (default {DEFAULT_PORTAL})")
        sp.add_argument("--username", help="ArcGIS username (ignored when ARCGIS_TOKEN is set)")
        sp.add_argument("--remember-hours", type=float, default=24, metavar="HOURS",
                        help="keep the sign-in token this long (default 24; 0 = do not save anything)")
        sp.add_argument("--password-command", metavar="CMD",
                        help="command that prints the password, instead of a prompt "
                             "(or set ARCGIS_PASSWORD_COMMAND)")

    sp = sub.add_parser("fetch", help="save an item's properties, JSON and resources to a new folder")
    sp.add_argument("item", help="32-character item id")
    sp.add_argument("--out", type=Path, required=True, help="new, empty folder")
    signin_options(sp)
    sp.set_defaults(func=cmd_fetch)

    sp = sub.add_parser("whoami", help="show who is signed in and which publishing privileges they have")
    signin_options(sp)
    sp.set_defaults(func=cmd_whoami)

    sp = sub.add_parser("signout", help="forget the saved sign-in")
    sp.add_argument("--portal", default=DEFAULT_PORTAL, help=f"portal URL (default {DEFAULT_PORTAL})")
    sp.add_argument("--all", action="store_true", help="forget the sign-ins for every portal")
    sp.set_defaults(func=cmd_signout)

    args = p.parse_args(argv)
    if args.cmd in ("maptour", "trip") and args.webmap and len(args.webmap) != 32:
        p.error("--webmap must be a 32-character item id")
    if args.cmd == "fetch" and not re.fullmatch(r"[0-9a-f]{32}", args.item):
        p.error("item must be a 32-character item id")
    try:
        return args.func(args)
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
