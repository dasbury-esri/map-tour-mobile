"""Tests for the maptour publisher. Run from publisher/: python3 -m unittest discover -s tests"""

from __future__ import annotations

import argparse
import email.parser
import email.policy
import json
import math
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import FIXTURE_DIR, GTM_GPX, make_jpeg  # noqa: E402
from maptour_publisher import cli  # noqa: E402
from maptour_publisher.exif import read_photo_info  # noqa: E402
from maptour_publisher.story import WEBMAP_ITEM_PLACEHOLDER, build_story  # noqa: E402
from maptour_publisher.trip import (Place, Trip, TrackLine, add_photo_places, attach_photos_by_time, load_gpx, load_trip,  # noqa: E402
                                    load_trip_geojson, move_place, parse_window_time, position_at,
                                    trim_trip, write_trip_geojson)
from maptour_publisher.geom import line_length_m, smooth_line  # noqa: E402
from maptour_publisher import mapimage  # noqa: E402

PACIFIC = timezone(timedelta(hours=-8))


def referenced_ids(doc: dict) -> tuple[set[str], set[str]]:
    """Every node id and resource id the document refers to (an independent walk of the graph)."""
    nodes, res = {doc["root"]}, set()

    def visit(v):
        if isinstance(v, str):
            if v.startswith("n-"):
                nodes.add(v)
            elif v.startswith("r-"):
                res.add(v)
        elif isinstance(v, list):
            for x in v:
                visit(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("text", "title", "summary", "byline", "id"):
                    visit(x)
    for n in doc["nodes"].values():
        visit(n.get("children", []))
        visit(n.get("data", {}))
    return nodes, res


class FixtureShape(unittest.TestCase):
    """The generated draft must have the same shape as the tour the owner built in the builder."""

    @classmethod
    def setUpClass(cls):
        cls.fx = json.loads((FIXTURE_DIR / "data.json").read_text())
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "t.gpx").write_text(GTM_GPX)
        trip = load_gpx(d / "t.gpx")
        trip.places[0].photos.append(make_jpeg(d / "a.jpg", width=700, height=500))
        cls.build = build_story(trip, title="Map Tour Mobile test", byline="David Asbury", seed=1)
        cls.doc = cls.build.draft

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def of_type(doc, t):
        return [n for n in doc["nodes"].values() if n["type"] == t]

    def test_story_children_in_fixture_order(self):
        def child_types(doc):
            return [doc["nodes"][c]["type"] for c in doc["nodes"][doc["root"]]["children"]]
        self.assertEqual(child_types(self.doc), child_types(self.fx))
        self.assertEqual(self.doc["nodes"][self.doc["root"]].keys(), self.fx["nodes"][self.fx["root"]].keys())

    def test_tour_node_keys(self):
        mine, theirs = self.of_type(self.doc, "tour")[0]["data"], self.of_type(self.fx, "tour")[0]["data"]
        published = json.loads((FIXTURE_DIR.parent / "s3-first-publish-2026-12-03" / "data.json").read_text())
        builder = self.of_type(published, "tour")[0]["data"]
        self.assertLessEqual(set(theirs), set(mine))
        self.assertEqual(set(mine), set(builder))  # exactly what the builder saves on publish
        self.assertEqual(mine["accentColor"], builder["accentColor"])
        for k in ("type", "subtype", "narrativePanelPosition", "narrativePanelSize"):
            self.assertEqual(mine[k], theirs[k], k)

    def test_place_keys_with_and_without_photo(self):
        mine = self.of_type(self.doc, "tour")[0]["data"]["places"]
        theirs = self.of_type(self.fx, "tour")[0]["data"]["places"]
        self.assertEqual(set(mine[0]), set(theirs[0]))  # with media
        self.assertEqual(set(mine[1]), set(theirs[1]))  # text only: no "media" key
        self.assertNotIn("media", mine[1])

    def test_place_references_resolve_like_fixture(self):
        for doc in (self.fx, self.doc):
            tour = self.of_type(doc, "tour")[0]["data"]
            geoms = doc["nodes"][tour["map"]]["data"]["geometries"]
            for pl in tour["places"]:
                self.assertIn(pl["featureId"], geoms)
                self.assertEqual(doc["nodes"][pl["title"]]["data"]["type"], "h3")
                for c in pl["contents"]:
                    self.assertEqual(doc["nodes"][c]["data"]["type"], "paragraph")
                if "media" in pl:
                    car = doc["nodes"][pl["media"]]
                    self.assertEqual(car["type"], "carousel")
                    for ch in car["children"]:
                        self.assertEqual(doc["nodes"][ch]["type"], "image")

    def test_geometry_shape(self):
        fx_geom = next(iter(self.of_type(self.fx, "tour-map")[0]["data"]["geometries"].values()))
        for g in self.of_type(self.doc, "tour-map")[0]["data"]["geometries"].values():
            self.assertLessEqual(set(g), set(fx_geom))
            self.assertEqual(g["type"], fx_geom["type"])
            self.assertEqual(set(g["nodes"][0]), set(fx_geom["nodes"][0]))

    def test_text_and_image_nodes(self):
        fx_text = self.of_type(self.fx, "text")
        fx_h3 = next(n for n in fx_text if n["data"]["type"] == "h3")
        h3 = [n for n in self.of_type(self.doc, "text") if n["data"]["type"] == "h3"][0]
        self.assertEqual(set(h3), set(fx_h3))
        self.assertEqual(h3["config"], fx_h3["config"])
        img, fx_img = self.of_type(self.doc, "image")[0], self.of_type(self.fx, "image")[0]
        self.assertEqual(set(img["data"]), set(fx_img["data"]))
        res = self.doc["resources"][img["data"]["image"]]
        fx_res = self.fx["resources"][fx_img["data"]["image"]]
        self.assertEqual(res["type"], fx_res["type"])
        self.assertEqual(set(res["data"]), set(fx_res["data"]))
        self.assertEqual(res["data"]["provider"], "item-resource")
        self.assertEqual((res["data"]["width"], res["data"]["height"]), (700, 500))

    def test_every_reference_exists(self):
        for doc in (self.fx, self.doc):
            nodes, res = referenced_ids(doc)
            self.assertLessEqual(nodes, set(doc["nodes"]))
            self.assertLessEqual(res, set(doc["resources"]))

    def test_text_is_escaped_and_split_into_paragraphs(self):
        tour = self.of_type(self.doc, "tour")[0]["data"]
        p0 = tour["places"][0]
        self.assertEqual(self.doc["nodes"][p0["title"]]["data"]["text"], "The Headquarters &amp; Seaport Village")
        paras = [self.doc["nodes"][c]["data"]["text"] for c in p0["contents"]]
        self.assertEqual(paras, ["San Diego Restaurant", "Second paragraph &lt;b&gt;not bold&lt;/b&gt;"])
        self.assertEqual(tour["places"][1]["contents"], [])

    def test_track_web_map_and_placeholder(self):
        tm = self.of_type(self.doc, "tour-map")[0]["data"]
        wm_res = self.doc["resources"][tm["basemap"]["value"]]
        self.assertEqual(wm_res["data"]["itemId"], WEBMAP_ITEM_PLACEHOLDER)
        paths = self.build.webmap["data"]["operationalLayers"][0]["featureCollection"]["layers"][0][
            "featureSet"]["features"][0]["geometry"]["paths"]
        self.assertEqual([len(p) for p in paths], [3, 2])
        # Web Mercator of lon -117.1690 (independent constant: 20037508.34 * lon / 180).
        self.assertAlmostEqual(paths[0][0][0], 20037508.342789244 * -117.1690 / 180, delta=0.02)

    def test_no_track_no_basemap(self):
        trip = load_gpx(Path(self.tmp.name) / "t.gpx")
        b = build_story(trip, include_track_webmap=False, seed=2)
        self.assertIsNone(b.webmap)
        self.assertNotIn("basemap", self.of_type(b.draft, "tour-map")[0]["data"])
        self.assertTrue(any("track is not shown" in w for w in b.warnings))


class WebMapBasemapFixture(unittest.TestCase):
    """The basemap reference must match the tour the owner gave a web map in the builder (S1b)."""

    def test_tour_map_and_webmap_resource_match_s1b(self):
        fx = json.loads((FIXTURE_DIR.parent / "s1b-guided-tour-webmap-2026-12-03" / "data.json").read_text())
        fx_tm = next(n for n in fx["nodes"].values() if n["type"] == "tour-map")["data"]
        fx_wm = fx["resources"][fx_tm["basemap"]["value"]]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.gpx").write_text(GTM_GPX)
            doc = build_story(load_gpx(Path(d) / "t.gpx"), webmap_item_id="8829db8eaad34345b4403b074f14c24d",
                              seed=4).draft
        tm = next(n for n in doc["nodes"].values() if n["type"] == "tour-map")["data"]
        published = json.loads((FIXTURE_DIR.parent / "s3-first-publish-2026-12-03" / "data.json").read_text())
        pub_tm = next(n for n in published["nodes"].values() if n["type"] == "tour-map")["data"]
        self.assertLessEqual(set(fx_tm), set(tm))
        self.assertEqual(set(tm), set(pub_tm))
        self.assertEqual(tm["defaultScale"], pub_tm["defaultScale"])
        self.assertEqual(tm["mode"], fx_tm["mode"])
        self.assertEqual(tm["basemap"]["type"], fx_tm["basemap"]["type"])
        wm = doc["resources"][tm["basemap"]["value"]]
        self.assertEqual(wm["type"], fx_wm["type"])
        self.assertEqual(wm["data"], fx_wm["data"])


class MapViewerShape(unittest.TestCase):
    """The track layer must have the shape Map Viewer itself saves for feature collections.

    Version 0.1.0 left out layerType; Map Viewer then showed "An error occurred
    loading this layer" (owner, web map 4e95b02753954e169d2f477b740473fe).
    """

    @classmethod
    def setUpClass(cls):
        cls.ref = json.loads((FIXTURE_DIR.parent / "mapviewer-feature-collection-shape.json").read_text())
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.gpx").write_text(GTM_GPX)
            cls.wm = build_story(load_gpx(Path(d) / "t.gpx"), seed=5).webmap["data"]

    def test_operational_layer(self):
        op = self.wm["operationalLayers"][0]
        allowed = set().union(*(m["operationalLayer_keys"] for m in self.ref["maps"])) | {"opacity"}
        self.assertLessEqual(set(op), allowed)
        self.assertEqual(op["layerType"], "ArcGISFeatureLayer")
        self.assertNotIn("featureCollectionType", op)  # markup/notes only; ours is a plain collection

    def test_layer_definition_and_feature_set(self):
        layer = self.wm["operationalLayers"][0]["featureCollection"]["layers"][0]
        for m in self.ref["maps"]:
            self.assertLessEqual(set(layer), set(m["layer_keys"]))
            self.assertLessEqual(set(layer["layerDefinition"]), set(m["layerDefinition_keys"]))
            self.assertEqual(set(layer["featureSet"]), set(m["featureSet_keys"]))
        self.assertIn("spatialReference", layer["layerDefinition"])
        self.assertIn("id", layer["layerDefinition"])

    def test_story_draft_keywords_match_builder_drafts(self):
        need = set(self.ref["storymap_drafts"]["keywords_on_all"])
        have = {k.split(":")[0] for k in cli.STORY_DRAFT_KEYWORDS}
        self.assertEqual(have, need)


class InitialView(unittest.TestCase):
    """The track web map opens on the trip, never zoomed in past about 1:10,000."""

    def test_extent_covers_trip_and_matches_s1b_form(self):
        s1b = json.loads((FIXTURE_DIR.parent / "s1b-guided-tour-webmap-2026-12-03" / "webmap" / "data.json").read_text())
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.gpx").write_text(GTM_GPX)
            wm = build_story(load_gpx(Path(d) / "t.gpx"), seed=6).webmap["data"]
        tg = wm["initialState"]["viewpoint"]["targetGeometry"]
        self.assertEqual(set(tg), set(s1b["initialState"]["viewpoint"]["targetGeometry"]))
        # Every track vertex lies inside the extent.
        for f in wm["operationalLayers"][0]["featureCollection"]["layers"][0]["featureSet"]["features"]:
            for path in f["geometry"]["paths"]:
                for x, y in path:
                    self.assertTrue(tg["xmin"] <= x <= tg["xmax"] and tg["ymin"] <= y <= tg["ymax"])

    def test_single_place_is_not_zoomed_in_too_far(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(Path(d) / "t.gpx")
        trip.places = trip.places[:1]
        trip.lines = [type(trip.lines[0])("dot", [[(trip.places[0].lon, trip.places[0].lat)] * 2])]
        tg = build_story(trip, seed=7).webmap["data"]["initialState"]["viewpoint"]["targetGeometry"]
        # 1:10,000 over 800 px at 96 dpi is 2,116.7 m of ground; at 32.71 N that is about 2,515.6 Web Mercator units.
        self.assertGreaterEqual(tg["xmax"] - tg["xmin"], 2515)


class Gpx(unittest.TestCase):
    def test_geo_trail_maps_gpx(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.gpx"
            p.write_text(GTM_GPX)
            trip = load_gpx(p)
        self.assertEqual(trip.title, "Seaport walk")
        self.assertEqual([pl.title for pl in trip.places],
                         ["The Headquarters & Seaport Village", "A location without an image"])
        self.assertEqual(trip.places[0].time.isoformat(), "2026-12-03T18:00:00+00:00")
        self.assertEqual(trip.places[1].description, "")
        self.assertEqual(len(trip.lines), 1)
        self.assertEqual(len(trip.lines[0].segments), 2)

    def test_geojson_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            trip.places[0].photos.append(make_jpeg(d / "a.jpg"))
            write_trip_geojson(trip, d / "trip.geojson")
            doc = json.loads((d / "trip.geojson").read_text())
            self.assertEqual(doc["features"][0]["properties"]["photos"], ["a.jpg"])
            back = load_trip_geojson(d / "trip.geojson")
        self.assertEqual([p.title for p in back.places], [p.title for p in trip.places])
        self.assertEqual(back.places[0].time, trip.places[0].time)
        self.assertEqual(len(back.lines[0].segments), 2)


class Exif(unittest.TestCase):
    def test_time_offset_gps_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = make_jpeg(Path(d) / "a.jpg", width=640, height=480, taken="2026:12:03 10:01:30",
                          offset="-08:00", gps=(32.7106406, -117.1699545))
            info = read_photo_info(p)
        self.assertEqual((info.width, info.height), (640, 480))
        self.assertEqual(info.taken_utc(timezone.utc).isoformat(), "2026-12-03T18:01:30+00:00")
        self.assertAlmostEqual(info.lat, 32.7106406, places=5)
        self.assertAlmostEqual(info.lon, -117.1699545, places=5)

    def test_rotated_photo_swaps_size(self):
        with tempfile.TemporaryDirectory() as d:
            info = read_photo_info(make_jpeg(Path(d) / "a.jpg", width=640, height=480, orientation=6))
        self.assertEqual((info.width, info.height), (480, 640))

    def test_garbage_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.jpg"
            p.write_bytes(b"\xff\xd8\xff\xe1\x00\x10Exif\x00\x00MM\x00*garbage")
            info = read_photo_info(p)
        self.assertIsNone(info.taken_local)


class PhotoMatching(unittest.TestCase):
    def test_match_by_time_with_assumed_zone(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            near_first = make_jpeg(d / "1.jpg", taken="2026:12:03 10:03:00")     # 18:03Z with -08:00
            near_second = make_jpeg(d / "2.jpg", taken="2026:12:03 18:28:00", offset="+00:00")
            far = make_jpeg(d / "3.jpg", taken="2026:12:03 13:00:00")            # 21:00Z
            no_time = make_jpeg(d / "4.jpg")
            res = attach_photos_by_time(trip, [near_first, near_second, far, no_time], PACIFIC,
                                        timedelta(minutes=15))
        got = {m.photo.name: (m.place.title if m.place else None) for m in res}
        self.assertEqual(got, {"1.jpg": "The Headquarters & Seaport Village",
                               "2.jpg": "A location without an image", "3.jpg": None, "4.jpg": None})


class PhotoPlaces(unittest.TestCase):
    """Photos that match no waypoint become their own places (a track-only GPX has no waypoints)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        # Track only: drop the waypoints.
        gpx = "\n".join(l for l in GTM_GPX.split("<trk>")[0].splitlines() if "<metadata>" in l or l.startswith("<?xml") or l.startswith("<gpx"))
        gpx += "\n<trk>" + GTM_GPX.split("<trk>")[1]
        (self.d / "t.gpx").write_text(gpx)
        self.trip = load_gpx(self.d / "t.gpx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_track_times_are_kept(self):
        self.assertEqual(self.trip.places, [])
        self.assertEqual(self.trip.lines[0].times[0][1].isoformat(), "2026-12-03T18:00:00+00:00")
        self.assertEqual(self.trip.lines[0].times[1], [None, None])

    def test_position_at_interpolates(self):
        # Halfway in time between 18:00Z (32.7106,-117.1699) and 18:30Z (32.7090,-117.1710).
        from datetime import datetime
        lon, lat = position_at(self.trip, datetime(2026, 12, 3, 18, 15, tzinfo=timezone.utc), timedelta(minutes=15))
        self.assertAlmostEqual(lat, (32.7106 + 32.7090) / 2, places=6)
        self.assertAlmostEqual(lon, (-117.1699 + -117.1710) / 2, places=6)
        self.assertIsNone(position_at(self.trip, datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc),
                                      timedelta(minutes=15)))

    def test_gps_photo_and_timed_photo_become_places_in_time_order(self):
        later = make_jpeg(self.d / "b.jpg", taken="2026:12:03 10:20:00", gps=(32.70, -117.18))  # 18:20Z
        earlier = make_jpeg(self.d / "a.jpg", taken="2026:12:03 10:10:00")                     # 18:10Z, no GPS
        lost = make_jpeg(self.d / "c.jpg", taken="2026:12:03 13:00:00")                        # no GPS, off track
        matches = attach_photos_by_time(self.trip, [later, earlier, lost], PACIFIC, timedelta(minutes=15))
        add_photo_places(self.trip, matches, PACIFIC, timedelta(minutes=15))
        self.assertEqual([p.title for p in self.trip.places], ["Photo 10:10", "Photo 10:20"])
        self.assertEqual([p.photos[0].name for p in self.trip.places], ["a.jpg", "b.jpg"])
        self.assertAlmostEqual(self.trip.places[1].lat, 32.70, places=5)
        reasons = {m.photo.name: m.reason for m in matches}
        self.assertIn("track position", reasons["a.jpg"])
        self.assertIn("GPS", reasons["b.jpg"])
        self.assertIn("not used", reasons["c.jpg"])
        build_story(self.trip, seed=3)  # builds without error


class Smoothing(unittest.TestCase):
    @staticmethod
    def zigzag(n=200, step_m=5.0, amp_m=4.0):
        # Due east along latitude 39.4, alternating +/- amp_m north/south. 1 deg lat = 111,000 m (approx.).
        dlon = step_m / (111320 * math.cos(math.radians(39.4)))
        return [(-123.6 + i * dlon, 39.4 + (amp_m if i % 2 else -amp_m) / 111000) for i in range(n)]

    def test_jitter_is_reduced_and_ends_stay(self):
        raw = self.zigzag()
        sm = smooth_line(raw, 30)
        self.assertEqual(sm[0], raw[0])
        self.assertEqual(sm[-1], raw[-1])
        inner = sm[3:-3]
        worst = max(abs(lat - 39.4) * 111000 for _, lat in inner)
        self.assertLess(worst, 1.0)  # 4 m zig-zag flattened to under 1 m away from the centre line
        self.assertLess(line_length_m(sm), 0.6 * line_length_m(raw))

    def test_zero_tolerance_is_identity(self):
        raw = self.zigzag(10)
        self.assertEqual(smooth_line(raw, 0), raw)


class PaekReference(unittest.TestCase):
    """Our 30 m smoothing against ArcGIS Pro's Smooth Line PAEK 30 m on the same real track."""

    def test_close_to_pro_paek_30(self):
        ref = FIXTURE_DIR.parent / "paek-reference-2026-12-03"
        pro_doc = json.loads((ref / "pro-paek30-track.json").read_text())
        pro = [tuple(pt[:2]) for f in pro_doc["features"] for path in f["geometry"]["paths"] for pt in path]
        raw = load_gpx(ref / "chamberlain-creek-falls-loop.gpx").lines[0].segments[0]
        ours = smooth_line(raw, 30)
        # Metres per degree near 39.4 N, an approximation independent of geom.py's projection.
        kx, ky = 111320 * math.cos(math.radians(39.4)), 110950

        def seg_dist(p, a, b):
            px, py = (p[0] - a[0]) * kx, (p[1] - a[1]) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            L = dx * dx + dy * dy
            t = 0 if L == 0 else max(0.0, min(1.0, (px * dx + py * dy) / L))
            return math.hypot(px - t * dx, py - t * dy)

        def mean_gap(P, Q):
            return sum(min(seg_dist(p, Q[i], Q[i + 1]) for i in range(len(Q) - 1)) for p in P) / len(P)
        gap = (mean_gap(ours, pro) + mean_gap(pro, ours)) / 2
        raw_gap = (mean_gap(raw, pro) + mean_gap(pro, raw)) / 2
        self.assertLess(gap, 0.5)
        self.assertLess(gap, raw_gap / 2)  # much closer to Pro's line than the raw track is


class MovePlace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "t.gpx").write_text(GTM_GPX)
        self.trip = load_gpx(d / "t.gpx")
        self.trip.places[1].photos.append(make_jpeg(d / "IMG_2.jpg"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_move_by_photo_to_coordinates(self):
        move_place(self.trip, "IMG_2.jpg=32.7,-117.2", PACIFIC)
        self.assertEqual((self.trip.places[1].lat, self.trip.places[1].lon), (32.7, -117.2))

    def test_move_by_title_to_track_time_reorders(self):
        # 09:55 Pacific = 17:55Z = the first track point; earlier than place 1 (18:00Z), so it moves first.
        move_place(self.trip, "A location without an image=@09:55", PACIFIC)
        first = self.trip.places[0]
        self.assertEqual(first.title, "A location without an image")
        self.assertAlmostEqual(first.lat, 32.7110, places=6)
        self.assertEqual(first.time.isoformat(), "2026-12-03T17:55:00+00:00")

    def test_bad_moves_are_refused(self):
        for spec in ("nope.jpg=1,2", "IMG_2.jpg=-117.2,32.7", "IMG_2.jpg=@23:00", "IMG_2.jpg"):
            with self.assertRaises(ValueError, msg=spec):
                move_place(self.trip, spec, PACIFIC)


class FakeArcGIS(BaseHTTPRequestHandler):
    calls: list = []

    def log_message(self, *a):
        pass

    def _reply(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        self.calls.append(("GET", u.path, {k: v[0] for k, v in q.items()}))
        if u.path.endswith("/community/self"):
            self._reply({"username": "tester", "role": "org_publisher", "userTypeId": "creatorUT",
                         "privileges": ["portal:user:createItem", "portal:publisher:publishFeatures"]}
                        if q.get("token") == ["T"] else {"error": {"code": 498}})
        elif u.path.endswith("/content/items/" + "a" * 32):
            self._reply({"id": "a" * 32, "title": "Hand-made", "type": "Web Map"})
        elif u.path.endswith("/content/items/" + "a" * 32 + "/data"):
            self._reply({"operationalLayers": [{"layerType": "MediaLayer"}]})
        elif u.path.endswith("/content/items/" + "a" * 32 + "/resources"):
            self._reply({"resources": [{"resource": "images/map.png"}, {"resource": "../evil.txt"}]})
        elif u.path.endswith("/resources/images/map.png") or u.path.endswith("/resources/images%2Fmap.png"):
            body = b"\x89PNG-bytes"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._reply({"error": {"code": 400, "message": "unexpected"}})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        ctype = self.headers["Content-Type"]
        if ctype.startswith("multipart/"):
            msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                f"Content-Type: {ctype}\r\n\r\n".encode() + raw)
            fields = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                fields[name] = part.get_payload(decode=True)
        else:
            fields = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
        self.calls.append(("POST", self.path, fields))
        if self.path.endswith("/generateToken"):
            import time
            ok = fields.get("username") == "tester" and fields.get("password") == "s3cret-pw"
            self._reply({"token": "T", "expires": int((time.time() + 86400) * 1000), "ssl": True} if ok
                        else {"error": {"code": 400, "message": "Invalid username or password."}})
            return
        if self.path.endswith("/addItem"):
            n = sum(1 for c in self.calls if c[1].endswith("/addItem"))
            self._reply({"success": True, "id": f"{n:032x}"})
        elif self.path.endswith("/addResources"):
            self._reply({"success": True})
        else:
            self._reply({"error": {"code": 400, "message": "unexpected"}})


class MapImageLayer(unittest.TestCase):
    """The field map as a web map media layer, checked against the one Map Viewer saved."""

    FIXTURE = FIXTURE_DIR.parent / "mapviewer-media-layer-2026-12-05" / "media-layer.json"

    def test_fit_reproduces_map_viewers_coefficients(self):
        layer = json.loads(self.FIXTURE.read_text())["layer"]
        g = layer["georeference"]
        src = [(p["x"], p["y"]) for p in g["controlPoints"]]
        # Where Map Viewer's own numbers put those four handles (a rectangle on the map).
        dst = [mapimage.apply_projective(g["coefficients"], x, y) for x, y in src]
        self.assertAlmostEqual(dst[0][0], dst[1][0], places=3)  # left handles share an X
        self.assertAlmostEqual(dst[1][1], dst[2][1], places=3)  # top handles share a Y
        self.assertGreater(dst[1][1], dst[0][1])                # y grows down the image, north is up
        fitted = mapimage.fit_projective(src, dst)
        # Compare where the two transforms put points, not the raw numbers: the perspective terms
        # (g, h, and the shear b) are so small that float rounding in the targets changes their
        # last digits without moving anything by more than about a nanometre.
        w, h = g["width"], g["height"]
        for x, y in ((0, 0), (w, 0), (0, h), (w, h), (w / 2, h / 2), (1000, 6000)):
            gx, gy = mapimage.apply_projective(fitted, x, y)
            wx, wy = mapimage.apply_projective(g["coefficients"], x, y)
            self.assertAlmostEqual(gx, wx, delta=1e-6)
            self.assertAlmostEqual(gy, wy, delta=1e-6)

    def test_layer_has_map_viewers_shape(self):
        theirs = json.loads(self.FIXTURE.read_text())["layer"]
        with tempfile.TemporaryDirectory() as d:
            jpg = make_jpeg(Path(d) / "m.jpg")
            w, h = mapimage.image_size(jpg)
            img = mapimage.MapImage(jpg, w, h, nw=(-122.265, 37.881), ne=(-122.112, 37.881),
                                    se=(-122.112, 37.734), sw=(-122.265, 37.734))
            ours = mapimage.media_layer(img, "x.jpeg", "Field map")
        self.assertEqual(set(ours) - {"visibility", "opacity"}, set(theirs))
        self.assertEqual(ours["layerType"], "MediaLayer")
        self.assertEqual(ours["mediaType"], "image")
        self.assertEqual(ours["url"], "./resources/media/x.jpeg")
        self.assertEqual(set(ours["georeference"]), set(theirs["georeference"]))
        self.assertEqual(ours["georeference"]["spatialReference"], theirs["georeference"]["spatialReference"])
        self.assertEqual(len(ours["georeference"]["coefficients"]), 8)
        self.assertEqual([tuple(p) for p in map(dict.values, ours["georeference"]["controlPoints"])],
                         [(0, h), (0, 0), (w, 0), (w, h)])

    def test_corners_land_where_the_image_corners_are(self):
        with tempfile.TemporaryDirectory() as d:
            jpg = make_jpeg(Path(d) / "m.jpg")
            w, h = mapimage.image_size(jpg)
            img = mapimage.MapImage(jpg, w, h, nw=(-122.265, 37.881), ne=(-122.112, 37.879),
                                    se=(-122.110, 37.734), sw=(-122.266, 37.733))  # a slightly skewed quad
            c = mapimage.georeference(img)["coefficients"]
        for (px, py), (lon, lat) in (((0, 0), img.nw), ((w, 0), img.ne), ((w, h), img.se), ((0, h), img.sw)):
            x, y = mapimage.apply_projective(c, px, py)
            ex, ey = mapimage.web_mercator(lon, lat)
            self.assertAlmostEqual(x, ex, places=4)
            self.assertAlmostEqual(y, ey, places=4)

    def test_world_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            jpg = make_jpeg(d / "m.jpg")
            w, h = mapimage.image_size(jpg)
            (d / "m.wld").write_text("0.0000231360\n0\n0\n-0.0000183150\n-122.2648301798\n37.8813354811\n")
            img = mapimage.from_world_file(jpg)
            self.assertAlmostEqual(img.nw[0], -122.2648301798 - 0.0000231360 / 2, places=9)
            self.assertAlmostEqual(img.nw[1], 37.8813354811 + 0.0000183150 / 2, places=9)
            self.assertAlmostEqual(img.se[0], img.nw[0] + 0.0000231360 * w, places=9)
            self.assertAlmostEqual(img.se[1], img.nw[1] - 0.0000183150 * h, places=9)
            (d / "m.wld").write_text("2.032\n0\n0\n-2.032\n-6665.19\n4194130.6\n")
            with self.assertRaises(mapimage.MapImageError) as cm:
                mapimage.from_world_file(jpg)
            self.assertIn("gdalwarp", str(cm.exception))
            (d / "m.wld").unlink()
            with self.assertRaises(mapimage.MapImageError):
                mapimage.from_world_file(jpg)

    def test_only_jpeg_and_png(self):
        with tempfile.TemporaryDirectory() as d:
            tif = Path(d) / "m.tif"
            tif.write_bytes(b"II*\x00" + b"\x00" * 40)
            with self.assertRaises(mapimage.MapImageError):
                mapimage.image_size(tif)
            png = Path(d) / "m.png"
            import struct as _s
            png.write_bytes(b"\x89PNG\r\n\x1a\n" + _s.pack(">I", 13) + b"IHDR" + _s.pack(">II", 640, 480) + b"\x08\x02\x00\x00\x00")
            self.assertEqual(mapimage.image_size(png), (640, 480))

    def test_in_a_bundle_and_in_the_tour_web_map(self):
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            jpg = make_jpeg(d / "m.jpg")
            (d / "m.wld").write_text("0.0000231360\n0\n0\n-0.0000183150\n-117.1730\n32.7120\n")
            self.assertEqual(cli.main(["trip", str(d / "t.gpx"), "--out", str(d / "b.trip.zip"),
                                       "--map-image", str(jpg)]), 0)
            b = load_bundle(d / "b.trip.zip")
            self.assertEqual((b.map_image.width, b.map_image.height), mapimage.image_size(jpg))
            self.assertEqual(b.manifest["map"]["image"]["path"], "map.jpg")
            # And a tour built from the bundle shows it under the track.
            self.assertEqual(cli.main(["maptour", str(d / "b.trip.zip"), "--out", str(d / "build")]), 0)
            wm = json.loads((d / "build" / "webmap.json").read_text())
            layers = wm["data"]["operationalLayers"]
            self.assertEqual([l["layerType"] for l in layers], ["MediaLayer", "ArcGISFeatureLayer"])
            name = layers[0]["url"].rsplit("/", 1)[1]
            self.assertEqual((d / "build" / "webmap-media" / name).read_bytes(), jpg.read_bytes())
            # --no-map-image leaves it out.
            self.assertEqual(cli.main(["maptour", str(d / "b.trip.zip"), "--out", str(d / "build2"),
                                       "--no-map-image"]), 0)
            wm2 = json.loads((d / "build2" / "webmap.json").read_text())
            self.assertEqual([l["layerType"] for l in wm2["data"]["operationalLayers"]], ["ArcGISFeatureLayer"])

    def test_a_track_with_no_places_makes_only_the_web_map(self):
        import re as _re
        no_places = _re.sub(r"<wpt .*?</wpt>\n", "", GTM_GPX, flags=_re.S)
        self.assertNotIn("<wpt", no_places)
        FakeArcGIS.calls = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        portal = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "t.gpx").write_text(no_places)
                jpg = make_jpeg(d / "m.jpg")
                (d / "m.wld").write_text("0.0000231360\n0\n0\n-0.0000183150\n-117.1730\n32.7120\n")
                with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}):
                    rc = cli.main(["maptour", str(d / "t.gpx"), "--map-image", str(jpg), "--out", str(d / "build"),
                                   "--publish", "--portal", portal, "--web-map-only"])
                self.assertEqual(rc, 0)
                self.assertFalse((d / "build" / "draft.json").exists())
                wm = json.loads((d / "build" / "webmap.json").read_text())
                self.assertEqual([l["layerType"] for l in wm["data"]["operationalLayers"]], ["MediaLayer", "ArcGISFeatureLayer"])
                adds = [c for c in FakeArcGIS.calls if c[1].endswith("/addItem")]
                self.assertEqual(len(adds), 1)  # the web map; no story
                self.assertEqual(len([c for c in FakeArcGIS.calls if c[2].get("resourcesPrefix") == b"media"]), 1)
                # No track either: nothing to make, and it says so.
                (d / "empty.gpx").write_text('<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"></gpx>')
                self.assertNotEqual(cli.main(["maptour", str(d / "empty.gpx"), "--out", str(d / "b2")]), 0)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_no_places_makes_a_story_with_an_empty_tour_over_the_track(self):
        import re as _re
        no_places = _re.sub(r"<wpt .*?</wpt>\n", "", GTM_GPX, flags=_re.S)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(no_places)
            self.assertEqual(cli.main(["maptour", str(d / "t.gpx"), "--out", str(d / "b")]), 0)
            draft = json.loads((d / "b" / "draft.json").read_text())
            tour = next(n for n in draft["nodes"].values() if n["type"] == "tour")
            self.assertEqual(tour["data"]["places"], [])
            tour_map = draft["nodes"][tour["data"]["map"]]
            self.assertEqual(tour_map["data"]["geometries"], {})
            self.assertEqual(tour_map["data"]["basemap"]["type"], "resource")  # the track's web map is the basemap
            self.assertTrue((d / "b" / "webmap.json").exists())
            # --web-map-only gives the web map alone.
            self.assertEqual(cli.main(["maptour", str(d / "t.gpx"), "--out", str(d / "b2"), "--web-map-only"]), 0)
            self.assertFalse((d / "b2" / "draft.json").exists())

    def test_upload_goes_to_the_web_maps_media_folder(self):
        FakeArcGIS.calls = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        portal = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "t.gpx").write_text(GTM_GPX)
                jpg = make_jpeg(d / "m.jpg")
                (d / "m.wld").write_text("0.0000231360\n0\n0\n-0.0000183150\n-117.1730\n32.7120\n")
                with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}):
                    rc = cli.main(["maptour", str(d / "t.gpx"), "--map-image", str(jpg), "--out", str(d / "build"),
                                   "--publish", "--portal", portal])
                self.assertEqual(rc, 0)
                adds = [c for c in FakeArcGIS.calls if c[1].endswith("/addResources")]
                media = [c for c in adds if c[2].get("resourcesPrefix") == b"media"]
                self.assertEqual(len(media), 1)
                self.assertIn("/items/" + f"{1:032x}" + "/addResources", media[0][1])  # the first item: the web map
                self.assertEqual(media[0][2]["file"], jpg.read_bytes())
        finally:
            srv.shutdown()
            srv.server_close()


class FetchAndWhoami(unittest.TestCase):
    def setUp(self):
        FakeArcGIS.calls = []
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.portal = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_whoami_lists_privileges(self):
        import contextlib
        import io
        buf = io.StringIO()
        with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}), contextlib.redirect_stdout(buf):
            rc = cli.main(["whoami", "--portal", self.portal])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("yes  publish hosted feature layers", out)
        self.assertIn("NO   publish hosted tile layers", out)

    def test_whoami_refuses_a_token_with_no_user(self):
        import contextlib
        import io
        err = io.StringIO()
        with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}), \
                mock.patch("maptour_publisher.arcgis_rest.ArcGISClient.user_info", return_value={"access": "public"}), \
                contextlib.redirect_stderr(err):
            rc = cli.main(["whoami", "--portal", self.portal])
        self.assertEqual(rc, 1)
        self.assertIn("does not belong to a signed-in user", err.getvalue())

    def test_fetch_saves_item_data_and_safe_resources(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "item"
            with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}):
                rc = cli.main(["fetch", "a" * 32, "--out", str(out), "--portal", self.portal])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads((out / "item.json").read_text())["title"], "Hand-made")
            self.assertEqual(json.loads((out / "data.json").read_text())["operationalLayers"][0]["layerType"], "MediaLayer")
            self.assertEqual((out / "resources" / "images" / "map.png").read_bytes(), b"\x89PNG-bytes")
            self.assertFalse((Path(d) / "evil.txt").exists())
            self.assertFalse((out / "resources" / "evil.txt").exists())

    def test_fetch_refuses_a_bad_id_and_a_used_folder(self):
        with self.assertRaises(SystemExit):
            cli.main(["fetch", "nope", "--out", "/tmp/never-made"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x").write_text("x")
            with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}):
                self.assertEqual(cli.main(["fetch", "a" * 32, "--out", d, "--portal", self.portal]), 2)


class PublishAgainstFakeServer(unittest.TestCase):
    def test_build_and_publish_sequence(self):
        FakeArcGIS.calls = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        portal = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "t.gpx").write_text(GTM_GPX)
                (d / "photos").mkdir()
                photo = make_jpeg(d / "photos" / "p1.jpg", taken="2026:12:03 10:01:00")
                with mock.patch.dict("os.environ", {"ARCGIS_TOKEN": "T"}):
                    rc = cli.main(["maptour", str(d / "t.gpx"), "--photos", str(d / "photos"),
                                   "--out", str(d / "build"), "--publish", "--portal", portal])
                self.assertEqual(rc, 0)
                published = json.loads((d / "build" / "published.json").read_text())
                photo_bytes = photo.read_bytes()
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertTrue(published["complete"])
        self.assertEqual([i["type"] for i in published["items"]], ["Web Map", "StoryMap"])
        posts = [c for c in FakeArcGIS.calls if c[0] == "POST"]
        self.assertEqual([p[1].rsplit("/", 1)[1] for p in posts],
                         ["addItem", "addItem", "addResources", "addResources"])
        wm_add, story_add, photo_up, draft_up = posts
        self.assertEqual(wm_add[2]["type"], "Web Map")
        self.assertEqual(story_add[2]["type"], "StoryMap")
        self.assertIn("smdraftresourceid:draft.json", story_add[2]["typeKeywords"].split(","))
        self.assertIn("/content/users/tester/items/" + "2".zfill(32) + "/addResources", photo_up[1])
        self.assertEqual(photo_up[2]["file"], photo_bytes)
        self.assertEqual(draft_up[2]["fileName"], b"draft.json")
        draft = json.loads(draft_up[2]["file"])
        self.assertNotIn(WEBMAP_ITEM_PLACEHOLDER, json.dumps(draft))
        wm_ref = [r for r in draft["resources"].values() if r["type"] == "webmap"][0]
        self.assertEqual(wm_ref["data"]["itemId"], "1".zfill(32))
        img = [r for r in draft["resources"].values() if r["type"] == "image"][0]
        self.assertEqual(img["data"]["resourceId"].encode(), photo_up[2]["fileName"])



class InAppPublishWrapper(unittest.TestCase):
    """app/src/main/python/pathcast_publish.py, the layer the app calls (run here with plain Python, as the app's
    Python is the same interpreter family; the app itself is not exercised)."""

    def setUp(self):
        wrapper_dir = str(Path(__file__).resolve().parents[2] / "app" / "src" / "main" / "python")
        if wrapper_dir not in sys.path:
            sys.path.insert(0, wrapper_dir)
        import pathcast_publish
        self.wrapper = pathcast_publish
        FakeArcGIS.calls = []
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.portal = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_publishes_with_the_token_and_reports_the_items(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            before = os.environ.get("ARCGIS_TOKEN")
            result = json.loads(self.wrapper.publish(d / "t.gpx", d / "build", "T", self.portal))
            self.assertEqual(os.environ.get("ARCGIS_TOKEN"), before, "the token must not stay in the environment")
        self.assertEqual(result["rc"], 0)
        self.assertTrue(result["published"]["complete"])
        self.assertEqual([i["type"] for i in result["published"]["items"]], ["Web Map", "StoryMap"])
        self.assertIsNone(result["error"])
        self.assertIn("Created draft story", self.wrapper.progress())
        self.assertNotIn("token", self.wrapper.progress().lower())
        self.assertTrue(all(c[2].get("token") in ("T", b"T") for c in FakeArcGIS.calls if c[0] == "POST"))

    def test_smoothing_reaches_the_published_track(self):
        zigzag = [(-122.2 + i * 0.0001, 37.8 + (0.00008 if i % 2 else 0)) for i in range(40)]
        gpx = ('<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
               + "".join(f'<trkpt lat="{y}" lon="{x}"/>' for x, y in zigzag) + "</trkseg></trk></gpx>")
        tracks = []
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "z.gpx").write_text(gpx)
            for n, metres in enumerate((0, 30)):
                result = json.loads(self.wrapper.publish(d / "z.gpx", d / str(n) / "build", "T", self.portal, metres))
                self.assertEqual(result["rc"], 0, result)
                tracks.append((d / str(n) / "build" / "webmap.json").read_text())
        self.assertNotEqual(tracks[0], tracks[1])

    def test_cancel_stops_before_the_next_request_and_lists_what_exists(self):
        from maptour_publisher import arcgis_rest
        real, sent = arcgis_rest._request, []

        def cancel_after_first_item(url, *args, **kwargs):
            sent.append(url.rsplit("/", 1)[-1])
            answer = real(url, *args, **kwargs)
            if url.endswith("/addItem"):
                self.wrapper.cancel()
            return answer

        with tempfile.TemporaryDirectory() as d, mock.patch.object(arcgis_rest, "_request", cancel_after_first_item):
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            self.wrapper.reset()
            result = json.loads(self.wrapper.publish(d / "t.gpx", d / "run" / "build", "T", self.portal))
        self.wrapper.reset()
        self.assertNotEqual(result["rc"], 0, result)
        self.assertTrue(result["cancelled"], result)
        self.assertEqual(sent[-1], "addItem", sent)
        self.assertEqual(sent.count("addItem"), 1, sent)
        self.assertFalse(result["published"]["complete"])
        self.assertEqual([i["type"] for i in result["published"]["items"]], ["Web Map"])

    def test_a_published_zip_leaves_no_unpacked_copy(self):
        """In the app Python never exits, so the publisher's exit-time clean-up would never run."""
        from maptour_publisher.bundle import write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "system-tmp").mkdir()
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            trip.places[0].photos.append(make_jpeg(d / "a.jpg"))
            write_bundle(trip, d / "w.trip.zip")
            with mock.patch.object(tempfile, "tempdir", str(d / "system-tmp")):
                result = json.loads(self.wrapper.publish(d / "w.trip.zip", d / "run" / "build", "T", self.portal))
                self.assertEqual(tempfile.tempdir, str(d / "system-tmp"), "the temp setting must be put back")
            self.assertEqual(result["rc"], 0, result)
            self.assertEqual([p.name for p in d.rglob("trip-bundle-*")], [])

    def test_a_failure_comes_back_as_a_result_not_an_exception(self):
        with tempfile.TemporaryDirectory() as d:
            result = json.loads(self.wrapper.publish(Path(d) / "missing.trip.zip", Path(d) / "build", "T", self.portal))
        self.assertNotEqual(result["rc"], 0)
        self.assertIsNone(result["published"])


class AltAndAttribution(unittest.TestCase):
    """Image alt text and attribution in the builder's form (fixture S3b)."""

    FX = FIXTURE_DIR.parent / "s3b-alt-attribution-2026-12-03" / "data.json"

    def _build(self, meta: dict, credit: str = ""):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            ph = make_jpeg(d / "a.jpg")
            trip.places[0].photos.append(ph)
            trip.places[0].photo_meta[ph] = meta
            trip.places[0].description = "It's steep"
            doc = build_story(trip, seed=9, photo_credit=credit).draft
        return [n for n in doc["nodes"].values() if n["type"] == "image"][0]["data"], doc

    def test_image_keys_are_ones_the_builder_uses(self):
        builder = json.loads(self.FX.read_text())
        builder_keys = set().union(*(n["data"].keys() for n in builder["nodes"].values() if n["type"] == "image"))
        img, _ = self._build({"alt": "A wooden staircase", "attribution": "photo: Jane O'Neil"})
        self.assertLessEqual(set(img), builder_keys)
        self.assertEqual(img["alt"], "A wooden staircase")
        self.assertEqual(img["attribution"], "photo: Jane O&apos;Neil")

    def test_empty_alt_is_left_out_and_credit_fills_attribution(self):
        img, doc = self._build({"alt": "  "}, credit="photo: D. A.")
        self.assertNotIn("alt", img)
        self.assertEqual(img["attribution"], "photo: D. A.")
        texts = [n["data"]["text"] for n in doc["nodes"].values() if n["type"] == "text"]
        self.assertIn("It&apos;s steep", texts)  # the builder stores an apostrophe this way (S3b)


class TripBundle(unittest.TestCase):
    """Trip bundle v1 (docs/trip-bundle-v1.md): write, read back, and refuse bad bundles."""

    def _trip(self, d: Path):
        (d / "t.gpx").write_text(GTM_GPX)
        trip = load_gpx(d / "t.gpx")
        trip.places[0].photos.append(make_jpeg(d / "a.jpg"))
        return trip

    def test_zip_and_folder_round_trip(self):
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for out in (d / "w.trip.zip", d / "wdir"):
                trip = self._trip(d)
                self.assertEqual(write_bundle(trip, out, title="Walk", webmap_item_id="a" * 32), [])
                b = load_bundle(out)
                self.assertEqual(b.manifest["format"], "trip-bundle")
                self.assertEqual(b.manifest["version"], 1)
                self.assertEqual(b.manifest["webmap_item_id"], "a" * 32)
                self.assertEqual(b.trip.title, "Walk")
                self.assertEqual([p.title for p in b.trip.places], [p.title for p in trip.places])
                self.assertEqual([p.time for p in b.trip.places], [p.time for p in trip.places])
                self.assertEqual(b.trip.places[0].photos[0].read_bytes(), (d / "a.jpg").read_bytes())
                self.assertEqual(b.trip.lines[0].segments, trip.lines[0].segments)
                self.assertEqual(b.trip.lines[0].times, trip.lines[0].times)
                self.assertEqual([p.id for p in b.trip.places], [p.id for p in trip.places])

    def test_a_zip_loads_when_the_temp_folder_is_reached_through_a_symlink(self):
        """Android's /data/data is a link to /data/user/0 (2026-12-07: "photo path ... escapes the bundle" in the app)."""
        import os
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "real").mkdir()
            os.symlink(d / "real", d / "link")
            write_bundle(self._trip(d), d / "w.trip.zip")
            with mock.patch.object(tempfile, "tempdir", str(d / "link")):
                b = load_bundle(d / "w.trip.zip")
            self.assertEqual(b.trip.places[0].photos[0].read_bytes(), (d / "a.jpg").read_bytes())

    def test_ids_are_stable_across_exports(self):
        from maptour_publisher.bundle import write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ids = []
            for n in (1, 2):
                write_bundle(self._trip(d), d / f"b{n}")
                doc = json.loads((d / f"b{n}" / "trip.geojson").read_text())
                ids.append([f["properties"]["id"] for f in doc["features"]])
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(len(set(ids[0])), len(ids[0]))

    def test_refuses_unknown_version_and_escaping_paths(self):
        import zipfile
        from maptour_publisher.bundle import BundleError, load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_bundle(self._trip(d), d / "b")
            m = json.loads((d / "b" / "manifest.json").read_text())
            (d / "b" / "manifest.json").write_text(json.dumps(dict(m, version=2)))
            with self.assertRaises(BundleError):
                load_bundle(d / "b")
            (d / "b" / "manifest.json").write_text(json.dumps(m))
            doc = json.loads((d / "b" / "trip.geojson").read_text())
            doc["features"][0]["properties"]["photos"] = [{"path": "photos/../../a.jpg"}]
            (d / "b" / "trip.geojson").write_text(json.dumps(doc))
            with self.assertRaises(BundleError):
                load_bundle(d / "b")
            with zipfile.ZipFile(d / "evil.trip.zip", "w") as z:
                z.writestr("manifest.json", json.dumps(m))
                z.writestr("../outside.txt", "x")
            with self.assertRaises(BundleError):
                load_bundle(d / "evil.trip.zip")
            self.assertFalse((d / "outside.txt").exists())

    def test_missing_photo_is_a_warning(self):
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_bundle(self._trip(d), d / "b")
            (d / "b" / "photos" / "a.jpg").unlink()
            b = load_bundle(d / "b")
        self.assertEqual(len(b.warnings), 1)
        self.assertEqual(b.trip.places[0].photos, [])

    def test_maptour_uses_the_bundle_webmap(self):
        from maptour_publisher.bundle import write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_bundle(self._trip(d), d / "w.trip.zip", webmap_item_id="b" * 32)
            self.assertEqual(cli.main(["maptour", str(d / "w.trip.zip"), "--out", str(d / "build")]), 0)
            draft = json.loads((d / "build" / "draft.json").read_text())
            made_webmap = (d / "build" / "webmap.json").exists()
        self.assertIn("b" * 32, json.dumps(draft))
        self.assertFalse(made_webmap)


try:
    import jsonschema  # third-party validator, independent of our code (ADR-015)
except ImportError:  # pragma: no cover
    jsonschema = None


@unittest.skipUnless(jsonschema, "python3-jsonschema not installed")
class TripBundleSchemas(unittest.TestCase):
    """Bundles the publisher writes are valid against schema/trip-bundle/, checked by jsonschema."""

    SCHEMAS = Path(__file__).resolve().parents[2] / "schema" / "trip-bundle"

    def test_written_bundle_is_valid(self):
        from maptour_publisher.bundle import write_bundle
        V = jsonschema.Draft202012Validator
        ms = json.loads((self.SCHEMAS / "manifest-v1.schema.json").read_text())
        ts = json.loads((self.SCHEMAS / "trip-v1.schema.json").read_text())
        V.check_schema(ms)
        V.check_schema(ts)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            trip.places[0].photos.append(make_jpeg(d / "a.jpg"))
            trip.places[0].photo_meta[trip.places[0].photos[0]] = {"caption": "c", "alt": "a", "attribution": "p"}
            write_bundle(trip, d / "b", webmap_item_id="c" * 32, map_info={"name": "m.pdf", "bounds": [-1, -1, 1, 1]})
            manifest = json.loads((d / "b" / "manifest.json").read_text())
            doc = json.loads((d / "b" / "trip.geojson").read_text())
        self.assertEqual([e.message for e in V(ms).iter_errors(manifest)], [])
        self.assertEqual([e.message for e in V(ts).iter_errors(doc)], [])
        # The schema is not vacuous: a version-2 manifest and an escaping photo path fail.
        self.assertTrue(list(V(ms).iter_errors(dict(manifest, version=2))))
        doc["features"][0]["properties"]["photos"] = [{"path": "photos/../x.jpg"}]
        self.assertTrue(list(V(ts).iter_errors(doc)))


class TimeWindow(unittest.TestCase):
    """--from/--to: last night's test point and the track before the walk are left out."""

    def trip(self):
        u = lambda d, h, m: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)
        # Pacific = UTC-8: 4 Dec 22:00 PT is 5 Dec 06:00 UTC; the walk is 5 Dec 08:00-09:00 PT.
        return Trip("Off-map area", [
            Place("test", "", 0, 0, u(5, 6, 0), [Path("a.jpg")]),
            Place("bridge", "", 0, 0, u(5, 16, 30)),
            Place("no time", "", 0, 0, None),
        ], [
            TrackLine("walk", [[(0, 0), (1, 1), (2, 2), (3, 3)], [(4, 4), (5, 5), (6, 6)]],
                      [[u(5, 15, 50), u(5, 16, 5), None, u(5, 16, 20)], [u(5, 16, 40), u(5, 17, 1), u(5, 17, 2)]]),
            TrackLine("drawn", [[(0, 0), (1, 1)]], [], kind="line"),
        ])

    def test_trim(self):
        t = self.trip()
        start = parse_window_time(t, "2026-12-05T08:00", PACIFIC, end=False)
        end = parse_window_time(t, "2026-12-05T09:00", PACIFIC, end=True)
        notes = trim_trip(t, start, end, PACIFIC)
        self.assertEqual([p.title for p in t.places], ["bridge", "no time"])
        walk = t.lines[0]
        self.assertEqual(walk.segments, [[(1, 1), (2, 2), (3, 3)]])
        self.assertEqual(walk.times, [[datetime(2026, 12, 5, 16, 5, tzinfo=timezone.utc), None,
                                       datetime(2026, 12, 5, 16, 20, tzinfo=timezone.utc)]])
        self.assertEqual(t.lines[1].name, "drawn")
        self.assertIn("dropped place 'test' (2026-12-04 22:00, 1 photo(s))", notes)
        self.assertIn("warning: kept place 'no time': it has no time", notes)
        self.assertIn("warning: kept line 'drawn': it has no times", notes)
        self.assertIn("trimmed track 'walk': kept 3 of 7 points, 2026-12-05 08:05 to 2026-12-05 08:20", notes)

    def test_hhmm_needs_a_date_when_the_trip_spans_days(self):
        with self.assertRaises(ValueError) as cm:
            parse_window_time(self.trip(), "08:00", PACIFIC, end=False)
        self.assertIn("2026-12-04, 2026-12-05", str(cm.exception))
        self.assertIn("2026-12-05T08:00", str(cm.exception))

    def test_date_only_is_the_whole_day(self):
        t = self.trip()
        self.assertEqual(parse_window_time(t, "2026-12-05", PACIFIC, end=False),
                         datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc))
        self.assertEqual(parse_window_time(t, "2026-12-05", PACIFIC, end=True),
                         datetime(2026, 12, 6, 7, 59, 59, 999999, tzinfo=timezone.utc))


class MapPdfInBundle(unittest.TestCase):
    """map.pdf: read from a bundle, kept when a bundle is rewritten, refused when it escapes."""

    def make(self, d: Path, pdf_entry: str | None = "map.pdf") -> Path:
        (d / "manifest.json").write_text(json.dumps({
            "format": "trip-bundle", "version": 1, "title": "t", "created": "2026-12-05T00:00:00Z",
            "creator": {"name": "x", "version": "1"},
            "map": {"name": "Quad", **({"pdf": pdf_entry} if pdf_entry else {})}}))
        (d / "trip.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]},
             "properties": {"kind": "place", "id": "00000000-0000-4000-8000-000000000001", "title": "a"}}]}))
        (d / "map.pdf").write_bytes(b"%PDF-1.4 stand-in")
        return d

    def test_read_and_rewritten(self):
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "in").mkdir()
            b = load_bundle(self.make(d / "in"))
            self.assertEqual(b.map_pdf.read_bytes(), b"%PDF-1.4 stand-in")
            out = d / "out.trip.zip"
            write_bundle(b.trip, out, map_info=b.manifest["map"], map_pdf=b.map_pdf)
            again = load_bundle(out)
            self.assertEqual(again.map_pdf.read_bytes(), b"%PDF-1.4 stand-in")
            self.assertEqual(again.manifest["map"], {"name": "Quad", "pdf": "map.pdf"})

    def test_missing_is_a_warning_and_escape_is_an_error(self):
        from maptour_publisher.bundle import BundleError, load_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a").mkdir()
            (d / "b").mkdir()
            a = self.make(d / "a", "gone.pdf")
            self.assertIsNone(load_bundle(a).map_pdf)
            self.assertTrue(any("missing" in w for w in load_bundle(a).warnings))
            with self.assertRaises(BundleError):
                load_bundle(self.make(d / "b", "../a/map.pdf"))


class GpsAccuracyNote(unittest.TestCase):
    """The app's automatic "GPS accuracy ±2 m" notes don't become a place's description."""

    def test_dropped_on_load(self):
        from maptour_publisher.bundle import load_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "manifest.json").write_text(json.dumps({"format": "trip-bundle", "version": 1, "title": "t"}))
            feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]},
                      "properties": {"kind": "place", "id": f"00000000-0000-4000-8000-00000000000{i}",
                                     "title": t, "description": desc}}
                     for i, (t, desc) in enumerate([("a", "GPS accuracy ±2 m"), ("b", "GPS accuracy ±12 ft"),
                                                    ("c", "Bridge. GPS accuracy ±2 m")])]
            (d / "trip.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
            b = load_bundle(d)
            self.assertEqual([p.description for p in b.trip.places], ["", "", "Bridge. GPS accuracy ±2 m"])
            self.assertEqual(len(b.warnings), 2)


class ClearLoadErrors(unittest.TestCase):
    """A missing file, a broken ZIP and a non-bundle folder each get their own message."""

    def test_messages(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "broken.trip.zip").write_bytes(b"not a zip")
            (d / "plain").mkdir()
            cases = {d / "missing.trip.zip": "no such file", d / "broken.trip.zip": "not a readable ZIP",
                     d / "plain": "without manifest.json"}
            for path, words in cases.items():
                with self.assertRaises(ValueError) as cm:
                    load_trip(path)
                self.assertIn(words, str(cm.exception))


class SavedSignIn(unittest.TestCase):
    """Sign in once with a password command; the next run reuses the token; signout forgets it."""

    def test_sign_in_reuse_and_signout(self):
        FakeArcGIS.calls = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeArcGIS)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        portal = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "t.gpx").write_text(GTM_GPX)
                env = {"XDG_CONFIG_HOME": str(d / "cfg")}
                with mock.patch.dict("os.environ", env), mock.patch("os.name", "posix"):
                    os_env_token = __import__("os").environ.pop("ARCGIS_TOKEN", None)
                    pw_cmd = f"{sys.executable} -c \"print('s3cret-pw')\""
                    rc1 = cli.main(["maptour", str(d / "t.gpx"), "--out", str(d / "b1"), "--publish",
                                    "--portal", portal, "--username", "tester", "--password-command", pw_cmd])
                    store = d / "cfg" / "map-tour-mobile" / "signin.json"
                    saved_text = store.read_text()
                    mode = store.stat().st_mode & 0o777
                    # Second run: a password command that would fail proves the saved token is used.
                    rc2 = cli.main(["maptour", str(d / "t.gpx"), "--out", str(d / "b2"), "--publish",
                                    "--portal", portal, "--password-command", "false"])
                    rc3 = cli.main(["signout", "--portal", portal])
                    gone = not __import__("json").loads(store.read_text()).get(portal)
                    if os_env_token is not None:
                        __import__("os").environ["ARCGIS_TOKEN"] = os_env_token
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual((rc1, rc2, rc3), (0, 0, 0))
        self.assertNotIn("s3cret-pw", saved_text)
        self.assertIn('"token": "T"', saved_text)
        self.assertEqual(mode, 0o600)
        self.assertEqual(sum(1 for c in FakeArcGIS.calls if c[1].endswith("/generateToken")), 1)
        self.assertTrue(gone)


class MissingTimeZoneDatabaseTest(unittest.TestCase):
    """Termux has no tz database unless tzdata is installed: starting up must not fail, and a time that needs
    the zone must say why."""

    def test_default_zone_missing_does_not_stop_startup(self):
        from unittest import mock
        from maptour_publisher import cli
        from datetime import datetime
        real = cli._tz
        def no_database(value):
            if value == cli.DEFAULT_TZ:
                raise argparse.ArgumentTypeError("no database")
            return real(value)
        with mock.patch.object(cli, "_tz", no_database):
            zone = cli._default_tz()
        with self.assertRaises(ValueError) as why:
            datetime(2026, 12, 6, 9, 0, tzinfo=zone).astimezone(timezone.utc)
        self.assertIn("tzdata", str(why.exception))
        self.assertIn("--photo-tz", str(why.exception))



class MapLibreExport(unittest.TestCase):
    def test_bundle_becomes_a_site_without_photo_positions(self):
        from maptour_publisher import maplibre
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            trip = load_gpx(d / "t.gpx")
            trip.places[0].description = "<script>x</script>\n\nSecond"
            photo = make_jpeg(d / "a.jpg", taken="2026:12:05 10:00:00", gps=(37.8, -122.2))
            # The helper writes headers only; give it a start-of-scan like a real camera file.
            photo.write_bytes(photo.read_bytes()[:-2] + b"\xff\xda\x00\x02pixels\xff\xd9")
            trip.places[0].photos.append(photo)
            write_bundle(trip, d / "w.trip.zip")
            maplibre.export(load_bundle(d / "w.trip.zip"), d / "site")
            text = (d / "site" / "config.js").read_text()
            config = json.loads(text[len("var config = "):-2])
            self.assertEqual(len(config["chapters"]), 1 + len(trip.places))
            body = "".join(c["description"] for c in config["chapters"])
            self.assertNotIn("<script>", body)
            self.assertIn("&lt;script&gt;", body)
            self.assertIn("photos/001.jpg", body)
            style = json.loads((d / "site" / "map" / "style.json").read_text())
            self.assertEqual([x["id"] for x in style["layers"]], ["osm", "track", "places"])
            before, after = read_photo_info(photo), read_photo_info(d / "site" / "photos" / "001.jpg")
            self.assertIsNotNone(before.taken_local, "the test photo must carry a time, or this proves nothing")
            self.assertIsNone(after.taken_local)
            self.assertIsNotNone(before.lat)
            self.assertIsNone(after.lat)
            self.assertEqual((after.width, after.height), (before.width, before.height))

    def test_the_copied_page_gets_a_plain_locator_map(self):
        from maptour_publisher import maplibre
        from maptour_publisher.bundle import load_bundle, write_bundle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "t.gpx").write_text(GTM_GPX)
            write_bundle(load_gpx(d / "t.gpx"), d / "w.trip.zip")
            (d / "tpl" / "dist").mkdir(parents=True)
            page = "<head></head>" + "\n".join(old for old, _ in maplibre.LOCATOR_PATCHES)
            (d / "tpl" / "index.html").write_text(page)
            maplibre.export(load_bundle(d / "w.trip.zip"), d / "site", d / "tpl")
            copied = (d / "site" / "index.html").read_text()
            self.assertEqual(copied.count("config.insetZoom"), 2)
            self.assertIn("config.insetStyle", copied)
            locator = json.loads((d / "site" / "map" / "locator.json").read_text())
            self.assertEqual([x["id"] for x in locator["layers"]], ["osm"])
            (d / "tpl" / "index.html").write_text("<head></head>changed")
            notes = maplibre.export(load_bundle(d / "w.trip.zip"), d / "site2", d / "tpl")
            self.assertTrue(any("locator" in n for n in notes), notes)

    def test_page_fixes_credit_label_and_zoom(self):
        from maptour_publisher import maplibre
        self.assertEqual(maplibre._figure("p.jpg", {"attribution": "Photo: Ada"}).count("Photo:"), 1)
        self.assertIn("Photo: Ada", maplibre._figure("p.jpg", {"attribution": "Ada"}))
        self.assertAlmostEqual(maplibre._place_zoom(37.8), 14.5, delta=0.05)
        self.assertLessEqual(maplibre._zoom_for(-122.2, 37.8, -122.2, 37.8), maplibre._place_zoom(37.8))
        self.assertLess(maplibre._zoom_for(-122.3, 37.7, -122.1, 37.9), 13)

    def test_stripping_keeps_orientation_and_drops_the_rest(self):
        from maptour_publisher import maplibre
        import struct
        tiff = (b"MM\x00\x2a\x00\x00\x00\x08" + struct.pack(">H", 2)
                + struct.pack(">HHIHH", 0x0112, 3, 1, 6, 0)
                + struct.pack(">HHII", 0x010F, 2, 7, 38) + struct.pack(">I", 0) + b"SECRET\x00")
        app1 = b"\xff\xe1" + struct.pack(">H", 8 + len(tiff)) + b"Exif\x00\x00" + tiff
        comment = b"\xff\xfe" + struct.pack(">H", 8) + b"SECRET"
        scan = b"\xff\xda\x00\x02pixels\xff\xd9"
        out = maplibre.strip_jpeg(b"\xff\xd8" + app1 + comment + scan + b"trailing SECRET")
        self.assertNotIn(b"SECRET", out)
        self.assertTrue(out.endswith(scan))
        self.assertIn(struct.pack(">HHIH", 0x0112, 3, 1, 6), out)


class StandingStill(unittest.TestCase):
    def line(self, offsets):
        """(east metres, north metres, seconds) -> points and times."""
        from maptour_publisher.trip import TrackLine
        k = 111320 * math.cos(math.radians(37.8))
        start = datetime(2026, 12, 5, 18, 0, tzinfo=timezone.utc)
        points = [(-122.2 + e / k, 37.8 + n / 110950) for e, n, _ in offsets]
        times = [start + timedelta(seconds=s) for *_, s in offsets]
        return points, times, TrackLine("t", [points], [times])

    # Walk east 60 m, stand for three minutes while GPS hops about, walk on.
    STOP = ([(10 * i, 0, 7 * i) for i in range(7)]
            + [(66, 7, 80), (59, -6, 120), (67, -5, 170), (60, 6, 230)]
            + [(80 + 10 * i, 0, 245 + 7 * i) for i in range(5)])

    def test_a_stop_becomes_one_point(self):
        from maptour_publisher.geom import collapse_stops
        points, times, _ = self.line(self.STOP)
        out = collapse_stops(points, times)
        self.assertLess(len(out), len(points) - 3)
        self.assertEqual((out[0], out[-1]), (points[0], points[-1]))
        self.assertLess(max(abs(y - 37.8) * 110950 for _, y in out), 3.0, "the hops north and south are gone")

    def test_walking_slowly_is_not_a_stop(self):
        from maptour_publisher.geom import collapse_stops
        points, times, _ = self.line([(6 * i, 0, 10 * i) for i in range(20)])  # 0.6 m/s
        self.assertEqual(collapse_stops(points, times), points)

    def test_without_times_nothing_changes(self):
        from maptour_publisher.geom import collapse_stops
        points, _, _ = self.line(self.STOP)
        self.assertEqual(collapse_stops(points, []), points)
        self.assertEqual(collapse_stops(points, [None] * len(points)), points)

    def test_a_stop_at_the_start_or_end_keeps_the_end_points(self):
        from maptour_publisher.geom import collapse_stops
        points, times, _ = self.line([(0, 0, 0), (6, 5, 60), (-5, 4, 120), (40, 0, 150), (80, 0, 180),
                                      (86, 5, 240), (75, -4, 300)])
        out = collapse_stops(points, times)
        self.assertEqual((out[0], out[-1]), (points[0], points[-1]))
        self.assertLess(len(out), len(points))

    def test_only_recorded_tracks_are_tidied(self):
        from maptour_publisher.story import drawn_segment
        points, _, line = self.line(self.STOP)
        self.assertNotEqual(drawn_segment(line, 0, 30, True), points)
        line.kind = "line"
        self.assertEqual(drawn_segment(line, 0, 30, True), points)

if __name__ == "__main__":
    unittest.main()

