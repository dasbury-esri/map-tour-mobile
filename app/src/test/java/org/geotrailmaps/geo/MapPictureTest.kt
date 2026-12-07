package org.geotrailmaps.geo

import org.geotrailmaps.geo.MapPicture.Region
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.cos
import kotlin.math.hypot

class MapPictureTest {
    private fun metres(lon: Double, lat: Double, p: LatLon) =
        hypot((p.lon - lon) * 111_320.0 * cos(Math.toRadians(lat)), (p.lat - lat) * 110_950.0)

    private fun oakland(): GeoReference {
        val info = GeoPdfParser.parse(File(javaClass.getResource("/geopdf/usgs_topoview_polyconic.pdf")!!.toURI()))
        return info.geo.also { assertNotNull(it) }!!
    }

    @Test
    fun sizeStaysInsideTheRenderWorkersLimits() {
        for ((w, h) in listOf(1582.0 to 1937.0, 612.0 to 792.0, 3000.0 to 4000.0, 10_000.0 to 400.0, 400.0 to 10_000.0, 400.0 to 400.0, 5000.0 to 5000.0)) {
            val s = MapPicture.size(Region(0.0, 0.0, w, h))
            assertTrue("$w x $h -> ${s.widthPx} x ${s.heightPx}", s.widthPx in 1..4096 && s.heightPx in 1..4096)
            assertTrue("pixels for $w x $h", s.widthPx.toLong() * s.heightPx <= 8_000_000L)
            assertTrue("scale ${s.scale}", s.scale <= MapPicture.MAX_SCALE)
            // The region is drawn whole: the picture reaches its far edges, within a pixel.
            assertTrue(s.widthPx / s.scale.toDouble() > w - 1.0 / s.scale - 1e-3)
            assertTrue(s.heightPx / s.scale.toDouble() > h - 1.0 / s.scale - 1e-3)
        }
        // A whole big page is limited by the pixel count; a small region is as sharp as the cap allows.
        val whole = MapPicture.size(Region(0.0, 0.0, 1582.0, 1937.0))
        assertTrue(whole.widthPx.toLong() * whole.heightPx > 7_000_000L)
        assertEquals(4f, MapPicture.size(Region(0.0, 0.0, 400.0, 400.0)).scale, 0.01f)
    }

    @Test
    fun aShortWalkGetsASmallRegionInsideThePage() {
        val geo = oakland()
        val c = geo.center
        val r = MapPicture.region(geo, 1582, 1937, listOf(c, LatLon(c.lat + 0.0005, c.lon + 0.0005)))
        assertEquals(MapPicture.MIN_SIDE, r.width, 1e-6)
        assertEquals(MapPicture.MIN_SIDE, r.height, 1e-6)
        assertTrue(r.left >= 0 && r.top >= 0 && r.right <= 1582 && r.bottom <= 1937)
        // Sharper than the whole page would be (1582 x 1937 points: 1.6 pixels a point).
        assertTrue("scale ${MapPicture.size(r).scale}", MapPicture.size(r).scale > 3f)
        // The walk is in the middle of it.
        val p = geo.toPage(c)
        assertTrue(p.x > r.left && p.x < r.right && p.y > r.top && p.y < r.bottom)
    }

    @Test
    fun aWalkAtTheEdgeKeepsItsRegionInsideThePage() {
        val geo = oakland()
        // Just inside the top-left corner of the page: the region moves right and down rather than off the page.
        val corner = geo.toLatLon(PagePoint(5.0, 5.0))
        val r = MapPicture.region(geo, 1582, 1937, listOf(corner))
        assertEquals(0.0, r.left, 1e-9)
        assertEquals(0.0, r.top, 1e-9)
        assertEquals(MapPicture.MIN_SIDE, r.width, 1e-6)
    }

    @Test
    fun theWholeMapCanBeAskedForWhateverTheWalk() {
        val geo = oakland()
        val c = geo.center
        val whole = Region(0.0, 0.0, 1582.0, 1937.0)
        val shortWalk = listOf(c, LatLon(c.lat + 0.0005, c.lon + 0.0005))
        assertEquals(whole, MapPicture.region(geo, 1582, 1937, shortWalk, MapPicture.Area.WHOLE_MAP))
        // ... and it is softer than the area around the walk, which is what the choice trades.
        val around = MapPicture.size(MapPicture.region(geo, 1582, 1937, shortWalk))
        assertTrue(MapPicture.size(whole).scale < around.scale)
    }

    @Test
    fun aLongWalkOrNoPointsGetsTheWholePage() {
        val geo = oakland()
        val whole = Region(0.0, 0.0, 1582.0, 1937.0)
        assertEquals(whole, MapPicture.region(geo, 1582, 1937, emptyList()))
        val big = listOf(geo.toLatLon(PagePoint(100.0, 100.0)), geo.toLatLon(PagePoint(1500.0, 1800.0)))
        assertEquals(whole, MapPicture.region(geo, 1582, 1937, big))
    }

    /**
     * Page corners from PROJ (cs2cs, American polyconic on Clarke 1866 with the NAD27 shift to WGS84) for the USGS
     * Oakland East quad's 1581.96 x 1937.12 point page. The picture here is 1582 x 1937 pixels at 1 pixel per point,
     * which differs from the real page by up to 0.12 point, about 1 m on the ground.
     */
    @Test
    fun cornersLandWhereProjPutsThePageCorners() {
        val geo = oakland()
        val corners = MapPicture.corners(geo, Region(0.0, 0.0, 1582.0, 1937.0), MapPicture.Size(1f, 1582, 1937))
        val expected = listOf(
            doubleArrayOf(-122.26470732, 37.88243686), // upper-left
            doubleArrayOf(-122.11245561, 37.88243826), // upper-right
            doubleArrayOf(-122.11260501, 37.73467222), // lower-right
            doubleArrayOf(-122.26455362, 37.73467082), // lower-left
        )
        for (i in 0..3) {
            val d = metres(expected[i][0], expected[i][1], corners[i])
            assertTrue("corner $i is ${"%.1f".format(d)} m from PROJ", d < 3.0)
        }
    }

    /** The same, for a region inside the page (page points 300..900 across, 400..1000 down, drawn at 2 pixels per point). */
    @Test
    fun cornersOfASubRegionLandWhereProjPutsThem() {
        val geo = oakland()
        val corners = MapPicture.corners(geo, Region(300.0, 400.0, 900.0, 1000.0), MapPicture.Size(2f, 1200, 1200))
        val expected = listOf(
            doubleArrayOf(-122.23581467, 37.85194002),
            doubleArrayOf(-122.17809299, 37.85194956),
            doubleArrayOf(-122.17809880, 37.80618090),
            doubleArrayOf(-122.23578483, 37.80617138),
        )
        for (i in 0..3) {
            val d = metres(expected[i][0], expected[i][1], corners[i])
            assertTrue("corner $i is ${"%.1f".format(d)} m from PROJ", d < 3.0)
        }
    }
}
