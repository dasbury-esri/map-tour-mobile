package org.geotrailmaps.geo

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

    @Test
    fun sizeStaysInsideTheRenderWorkersLimits() {
        for ((w, h) in listOf(1582 to 1937, 612 to 792, 3000 to 4000, 10_000 to 200, 200 to 10_000, 1 to 1, 5000 to 5000)) {
            val s = MapPicture.size(w, h)
            assertTrue("$w x $h -> ${s.widthPx} x ${s.heightPx}", s.widthPx in 1..4096 && s.heightPx in 1..4096)
            assertTrue("pixels for $w x $h", s.widthPx.toLong() * s.heightPx <= 8_000_000L)
            assertTrue("scale ${s.scale}", s.scale <= MapPicture.MAX_SCALE)
            // The page is drawn whole: the picture reaches the page's far edges, within a pixel.
            assertTrue(s.widthPx / s.scale.toDouble() > w - 1.0 / s.scale - 1e-3)
            assertTrue(s.heightPx / s.scale.toDouble() > h - 1.0 / s.scale - 1e-3)
        }
        // The Oakland quad (1582 x 1937 points) is limited by the pixel count, not the side.
        val oakland = MapPicture.size(1582, 1937)
        assertTrue(oakland.widthPx.toLong() * oakland.heightPx > 7_000_000L)
        // A small page isn't blown up past the cap.
        assertEquals(3f, MapPicture.size(100, 100).scale, 0.01f)
    }

    /**
     * The four corners of the page, from PROJ (cs2cs, American polyconic on Clarke 1866 with the NAD27 shift to
     * WGS84), for the 1581.96 x 1937.12 point page of the USGS Oakland East quad. The picture here is 1582 x 1937
     * pixels at 1 pixel per point, which differs from the real page by up to 0.12 point, about 1 m on the ground.
     */
    @Test
    fun cornersLandWhereProjPutsThePageCorners() {
        val info = GeoPdfParser.parse(File(javaClass.getResource("/geopdf/usgs_topoview_polyconic.pdf")!!.toURI()))
        val geo = info.geo
        assertNotNull(geo)
        val corners = MapPicture.corners(geo!!, MapPicture.Size(1f, 1582, 1937))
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
}
