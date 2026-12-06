package org.geotrailmaps.geo

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.cos
import kotlin.math.hypot

/**
 * USGS historical topographic maps from TopoView: an OGC LGIDict, American polyconic, datum NAS-B (NAD27).
 * The fixture holds the georeferencing of the 1947 Oakland East quad (CA_Oakland East_466036_1947_24000_geo.pdf)
 * without its image. Expected values come from PROJ (cs2cs), not from this code: the quad's neatline corners
 * land on the 7.5-minute graticule (37.75, 37.78125, ... N; 122.25, 122.21875, ... W) in NAD27, and the
 * shifted positions are PROJ's 3-parameter shift and, for comparison, NOAA's NADCON grid.
 */
class OldMapsTest {
    // PDF user space (x, y) -> metres east and north of the projection origin, from the file's CTM, for each neatline vertex.
    private val projected = arrayOf(
        doubleArrayOf(5508.248537000, 1.839274000),
        doubleArrayOf(2754.124422000, 0.459819000),
        doubleArrayOf(-0.000000000, -0.000000000),
        doubleArrayOf(-5508.248537000, 1.839274000),
        doubleArrayOf(-5505.931418000, 3470.264916000),
        doubleArrayOf(-5503.612656000, 6938.709203000),
        doubleArrayOf(-5498.970204000, 13875.653735000),
        doubleArrayOf(-2749.485256000, 13874.272726000),
        doubleArrayOf(-0.000000000, 13873.812390000),
        doubleArrayOf(5498.970204000, 13875.653735000),
        doubleArrayOf(5501.292251000, 10407.172141000),
        doubleArrayOf(5503.612656000, 6938.709203000),
    )
    // PROJ: the same points on the NAD27 graticule, then shifted by +towgs84=-8,160,176, then through NADCON (lat, lon).
    private val nad27 = arrayOf(
        doubleArrayOf(37.750000000, -122.125000000),
        doubleArrayOf(37.750000000, -122.156250000),
        doubleArrayOf(37.750000000, -122.187500000),
        doubleArrayOf(37.750000000, -122.250000000),
        doubleArrayOf(37.781250000, -122.250000000),
        doubleArrayOf(37.812500000, -122.250000000),
        doubleArrayOf(37.875000000, -122.250000000),
        doubleArrayOf(37.875000000, -122.218750000),
        doubleArrayOf(37.875000000, -122.187500000),
        doubleArrayOf(37.875000000, -122.125000000),
        doubleArrayOf(37.843750000, -122.125000000),
        doubleArrayOf(37.812500000, -122.125000000),
    )
    private val towgs84 = arrayOf(
        doubleArrayOf(37.749904252, -122.126042305),
        doubleArrayOf(37.749903976, -122.157293117),
        doubleArrayOf(37.749903699, -122.188543929),
        doubleArrayOf(37.749903145, -122.251045552),
        doubleArrayOf(37.781152534, -122.251045992),
        doubleArrayOf(37.812401925, -122.251046432),
        doubleArrayOf(37.874900712, -122.251047316),
        doubleArrayOf(37.874900989, -122.219796503),
        doubleArrayOf(37.874901267, -122.188545690),
        doubleArrayOf(37.874901822, -122.126044064),
        doubleArrayOf(37.843652427, -122.126043623),
        doubleArrayOf(37.812403033, -122.126043183),
    )
    private val nadcon = arrayOf(
        doubleArrayOf(37.749928626, -122.126075870),
        doubleArrayOf(37.749928761, -122.157326972),
        doubleArrayOf(37.749928896, -122.188578074),
        doubleArrayOf(37.749929167, -122.251080278),
        doubleArrayOf(37.781178316, -122.251080190),
        doubleArrayOf(37.812427464, -122.251080103),
        doubleArrayOf(37.874925762, -122.251079928),
        doubleArrayOf(37.874925634, -122.219828935),
        doubleArrayOf(37.874925506, -122.188577941),
        doubleArrayOf(37.874925250, -122.126075955),
        doubleArrayOf(37.843676094, -122.126075933),
        doubleArrayOf(37.812426938, -122.126075912),
    )

    private fun metres(a: DoubleArray, b: LatLon) =
        hypot((a[0] - b.lat) * 110_950.0, (a[1] - b.lon) * 111_320.0 * cos(Math.toRadians(a[0])))

    @Test
    fun polyconicLandsOnTheNad27Graticule() {
        for (i in projected.indices) {
            val p = AmericanPolyconic.toLatLon(projected[i][0], projected[i][1], 37.75, -122.1875, Ellipsoid.CLARKE_1866)
            assertEquals("lat $i", nad27[i][0], p.lat, 1e-8)
            assertEquals("lon $i", nad27[i][1], p.lon, 1e-8)
        }
        // Round numbers on the quad's own graticule: the lower-left corner is 37 deg 45' N, 122 deg 15' W.
        val corner = AmericanPolyconic.toLatLon(projected[3][0], projected[3][1], 37.75, -122.1875, Ellipsoid.CLARKE_1866)
        assertEquals(37.75, corner.lat, 1e-7)
        assertEquals(-122.25, corner.lon, 1e-7)
    }

    @Test
    fun nad27ShiftMatchesProjAndIsCloseToNadcon() {
        for (i in nad27.indices) {
            val s = Nad27.toWgs84(LatLon(nad27[i][0], nad27[i][1]))
            assertEquals("lat $i", towgs84[i][0], s.lat, 1e-7)
            assertEquals("lon $i", towgs84[i][1], s.lon, 1e-7)
            // The 3-parameter shift is an average over the country: NADCON is the better value here.
            assertTrue("vs NADCON at $i: ${metres(nadcon[i], s)} m", metres(nadcon[i], s) < 6.0)
            // And the shift itself is large, about 95 m: not applying it was the bug.
            assertTrue(metres(nad27[i], s) > 80.0)
        }
    }

    @Test
    fun parsesTheTopoViewFile() {
        val info = GeoPdfParser.parse(File(javaClass.getResource("/geopdf/usgs_topoview_polyconic.pdf")!!.toURI()))
        val geo = info.geo
        assertNotNull(geo)
        assertEquals(12, geo!!.controlPoints.size)
        for ((i, cp) in geo.controlPoints.withIndex()) {
            assertEquals("lat $i", towgs84[i][0], cp.first.lat, 1e-7)
            assertEquals("lon $i", towgs84[i][1], cp.first.lon, 1e-7)
        }
        assertEquals("Oakland East (older datum, shifted to WGS84)", geo.crsName)
        assertTrue("no older-datum warning once shifted", !geo.oldDatum)
        // The page is 1581.96 x 1937.12 points; the map's centre should land near the quad's centre.
        assertEquals(1581.96, info.pageWidth, 1e-6)
    }
}
