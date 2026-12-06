package org.geotrailmaps.geo

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.cos
import kotlin.math.hypot

/**
 * Maps on NAD27 other than the TopoView polyconic ones (OldMapsTest): geographic and UTM in an OGC LGIDict, and an
 * ISO 32000 viewport with a NAD27 GCS. The fixtures are small PDFs with no page content. Expected values are PROJ's
 * (cs2cs: Clarke 1866 with +towgs84=-8,160,176, the same model as [Nad27], and for the geographic and ISO maps also
 * NOAA's NADCON grid, which is the better value: the model is within about 4 m of it here).
 */
class OldDatumTest {
    private fun geo(name: String): GeoReference {
        val info = GeoPdfParser.parse(File(javaClass.getResource("/geopdf/$name")!!.toURI()))
        assertNotNull(name, info.geo)
        return info.geo!!
    }

    private fun metres(a: DoubleArray, p: LatLon) =
        hypot((p.lat - a[0]) * 110_950.0, (p.lon - a[1]) * 111_320.0 * cos(Math.toRadians(a[0])))

    // Corners in the order each reader produces them. PROJ, +towgs84.
    private val geographic = arrayOf(
        doubleArrayOf(37.699903680, -122.301046150), doubleArrayOf(37.699904220, -122.241044590),
        doubleArrayOf(37.779902650, -122.241045710), doubleArrayOf(37.779902110, -122.301047270),
    )
    private val geographicNadcon = arrayOf(
        doubleArrayOf(37.699931170, -122.301080570), doubleArrayOf(37.699930700, -122.241079350),
        doubleArrayOf(37.779928310, -122.241079850), doubleArrayOf(37.779928650, -122.301080790),
    )
    private val utm = arrayOf(
        doubleArrayOf(37.677580660, -122.434045040), doubleArrayOf(37.677234530, -122.366006400),
        doubleArrayOf(37.749336990, -122.365391730), doubleArrayOf(37.749684010, -122.433496330),
    )
    private val iso = arrayOf( // lower-left, upper-left, upper-right, lower-right
        doubleArrayOf(37.699903680, -122.301046150), doubleArrayOf(37.779902110, -122.301047270),
        doubleArrayOf(37.779902650, -122.241045710), doubleArrayOf(37.699904220, -122.241044590),
    )

    @Test
    fun geographicNad27IsShifted() {
        val g = geo("lgi_geographic_nad27.pdf")
        for (i in 0..3) {
            val p = g.controlPoints[i].first
            assertEquals("lat $i", geographic[i][0], p.lat, 1e-7)
            assertEquals("lon $i", geographic[i][1], p.lon, 1e-7)
            assertTrue("vs NADCON at $i: ${metres(geographicNadcon[i], p)} m", metres(geographicNadcon[i], p) < 6.0)
        }
        assertFalse(g.oldDatum)
    }

    @Test
    fun utmNad27UsesClarkeAndIsShifted() {
        val g = geo("lgi_utm_nad27.pdf")
        for (i in 0..3) {
            val p = g.controlPoints[i].first
            assertEquals("lat $i", utm[i][0], p.lat, 1e-7)
            assertEquals("lon $i", utm[i][1], p.lon, 1e-7)
        }
        assertFalse(g.oldDatum)
    }

    @Test
    fun isoNad27IsShifted() {
        val g = geo("iso_nad27.pdf")
        for (i in 0..3) {
            val p = g.controlPoints[i].first
            assertEquals("lat $i", iso[i][0], p.lat, 1e-7)
            assertEquals("lon $i", iso[i][1], p.lon, 1e-7)
        }
        assertFalse(g.oldDatum)
        assertEquals("EPSG:4267 older datum, shifted to WGS84", g.crsName)
    }

    @Test
    fun outsideTheContinentalUsKeepsItsPositionsAndTheWarning() {
        // Interior Alaska: NAD27's offset differs there, so nothing is moved and the older-datum warning stays.
        val g = geo("iso_nad27_alaska.pdf")
        val gpts = arrayOf(doubleArrayOf(64.80, -147.80), doubleArrayOf(64.88, -147.80), doubleArrayOf(64.88, -147.70), doubleArrayOf(64.80, -147.70))
        for (i in 0..3) {
            assertEquals(gpts[i][0], g.controlPoints[i].first.lat, 1e-9)
            assertEquals(gpts[i][1], g.controlPoints[i].first.lon, 1e-9)
        }
        assertTrue(g.oldDatum)
    }

    @Test
    fun theUsBoxIsWhereTheShiftIsGood() {
        assertTrue(Nad27.inConus(LatLon(37.7, -122.3)))
        assertTrue(Nad27.inConus(LatLon(25.8, -80.2))) // Miami
        assertTrue(Nad27.inConus(LatLon(47.6, -122.3))) // Seattle
        assertFalse(Nad27.inConus(LatLon(64.8, -147.8))) // Fairbanks
        assertFalse(Nad27.inConus(LatLon(21.3, -157.9))) // Honolulu
        assertFalse(Nad27.inConus(LatLon(53.5, -113.5))) // Edmonton
    }
}
