import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import make_jpeg  # noqa: E402
from maptour_publisher.cone import DEFAULT_FIELD_OF_VIEW, cones, far_distance, field_of_view, ring  # noqa: E402
from maptour_publisher.exif import read_photo_info  # noqa: E402
from maptour_publisher.story import build_story  # noqa: E402
from maptour_publisher.trip import Place, Trip  # noqa: E402

LAT, LON = 37.74, -119.59


class ConeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def photo(self, name="a.jpg", **kw):
        return make_jpeg(self.tmp / name, **kw)

    def trip(self, *photos, declination=None):
        return Trip("T", [Place("Falls", "", LAT, LON, None, list(photos))], [], declination)

    def test_reads_direction_reference_and_focal_length(self):
        info = read_photo_info(self.photo(direction=(123.45, "M"), focal35=26))
        self.assertEqual((info.direction, info.direction_is_true, info.focal_35mm), (123.45, False, 26))
        self.assertTrue(read_photo_info(self.photo(direction=(5, "T"))).direction_is_true)
        self.assertIsNone(read_photo_info(self.photo(gps=(LAT, LON))).direction)

    def test_field_of_view_is_narrower_upright_than_on_its_side(self):
        wide = field_of_view(read_photo_info(self.photo(width=4000, height=3000, focal35=26)))
        tall = field_of_view(read_photo_info(self.photo(width=4000, height=3000, focal35=26, orientation=6)))
        self.assertAlmostEqual(wide, 67.3, delta=0.2)
        self.assertAlmostEqual(tall, 53.0, delta=0.2)
        self.assertEqual(field_of_view(read_photo_info(self.photo())), DEFAULT_FIELD_OF_VIEW)

    def test_declination_corrects_magnetic_directions_only(self):
        magnetic, true = self.photo("m.jpg", direction=(350, "M")), self.photo("t.jpg", direction=(350, "T"))
        self.assertEqual([c["heading"] for c in cones(self.trip(magnetic, true).places, 13.0, 10000)], [3.0, 350.0])

    def test_sector_reaches_the_far_distance_to_the_east(self):
        r = ring({"lon": LON, "lat": LAT, "heading": 90, "fov": 60, "far": 30})
        self.assertEqual(r[0], r[-1])
        apex, stretch = r[0], 1 / math.cos(math.radians(LAT))
        for x, y in r[1:-1]:
            self.assertAlmostEqual(math.hypot(x - apex[0], y - apex[1]) / stretch, 30, delta=0.05)
            self.assertGreater(x, apex[0])
        self.assertGreater(r[1][1], r[-2][1])  # left edge first: north of the right edge when facing east

    def test_a_photo_with_a_direction_gets_a_web_map_without_a_track(self):
        build = build_story(self.trip(self.photo(direction=(90, "T"))))
        layers = build.webmap["data"]["operationalLayers"]
        self.assertEqual([layer["id"] for layer in layers], ["photo-direction", "track"])
        features = layers[0]["featureCollection"]["layers"][0]["featureSet"]["features"]
        self.assertEqual(features[0]["attributes"]["CameraHeading"], 90)
        self.assertEqual(build.warnings, [])

    def test_uncorrected_magnetic_direction_is_reported(self):
        warnings = build_story(self.trip(self.photo(direction=(90, "M")))).warnings
        self.assertTrue(any("magnetic north" in w for w in warnings), warnings)

    def test_length_follows_the_zoom_a_place_opens_at(self):
        self.assertAlmostEqual(far_distance(LAT, 10000), 104.6, delta=0.2)
        self.assertAlmostEqual(far_distance(LAT, 2500), far_distance(LAT, 10000) / 4, delta=0.1)

    def test_no_direction_no_layer(self):
        self.assertIsNone(build_story(self.trip(self.photo())).webmap)


if __name__ == "__main__":
    unittest.main()
