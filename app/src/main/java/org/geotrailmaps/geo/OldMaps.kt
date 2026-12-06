package org.geotrailmaps.geo

import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin
import kotlin.math.sqrt

// PathCast: what a USGS historical topographic map (TopoView GeoPDF) needs: the American
// polyconic projection, and the NAD27 datum shifted to WGS84. Kept apart from upstream's files.

/** An ellipsoid by its semi-major axis and flattening. */
class Ellipsoid(val a: Double, val f: Double) {
    val e2 = f * (2 - f)

    companion object {
        /** Clarke 1866, the ellipsoid of NAD27. */
        val CLARKE_1866 = Ellipsoid(6378206.4, 1 / 294.9786982)
        val WGS84 = Ellipsoid(6378137.0, 1 / 298.257223563)
    }
}

object Nad27 {
    // NAD27 (CONUS mean) to WGS84 in metres, NIMA TR8350.2. Checked against NOAA's NADCON grid in
    // California only: within about 4 m at sample points there (the shift itself is about 95 m).
    private const val DX = -8.0
    private const val DY = 160.0
    private const val DZ = 176.0

    /** A NAD27 position as WGS84: a 3-parameter shift through earth-centred coordinates. */
    fun toWgs84(p: LatLon): LatLon {
        val from = Ellipsoid.CLARKE_1866
        val phi = Math.toRadians(p.lat)
        val lambda = Math.toRadians(p.lon)
        val n = from.a / sqrt(1 - from.e2 * sin(phi) * sin(phi))
        val x = n * cos(phi) * cos(lambda) + DX
        val y = n * cos(phi) * sin(lambda) + DY
        val z = n * (1 - from.e2) * sin(phi) + DZ
        val to = Ellipsoid.WGS84
        val r = hypot(x, y)
        var lat = atan2(z, r * (1 - to.e2))
        repeat(8) {
            val nn = to.a / sqrt(1 - to.e2 * sin(lat) * sin(lat))
            val h = r / cos(lat) - nn
            lat = atan2(z, r * (1 - to.e2 * nn / (nn + h)))
        }
        return LatLon(Math.toDegrees(lat), Math.toDegrees(atan2(y, x)))
    }
}

/** The American polyconic projection (Snyder, Map Projections: A Working Manual, section 18). */
object AmericanPolyconic {
    private fun meridianArc(phi: Double, e: Ellipsoid): Double {
        val e2 = e.e2
        val e4 = e2 * e2
        val e6 = e4 * e2
        return e.a * ((1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi -
            (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * sin(2 * phi) +
            (15 * e4 / 256 + 45 * e6 / 1024) * sin(4 * phi) -
            (35 * e6 / 3072) * sin(6 * phi))
    }

    /** Easting and northing, in metres from the origin, of [phi] and longitude offset [dLambda] (radians). */
    private fun forward(phi: Double, dLambda: Double, m0: Double, e: Ellipsoid): Pair<Double, Double> {
        if (abs(phi) < 1e-10) return e.a * dLambda to -m0
        val s = sin(phi)
        val n = e.a / sqrt(1 - e.e2 * s * s)
        val cot = cos(phi) / s
        val theta = dLambda * s
        return n * cot * sin(theta) to meridianArc(phi, e) - m0 + n * cot * (1 - cos(theta))
    }

    /**
     * The position, on [ellipsoid], of [x] east and [y] north (metres) of the origin at
     * [originLat], [centralMeridian] (degrees). Solved by Newton's method on [forward].
     */
    fun toLatLon(x: Double, y: Double, originLat: Double, centralMeridian: Double, ellipsoid: Ellipsoid): LatLon {
        val m0 = meridianArc(Math.toRadians(originLat), ellipsoid)
        var phi = Math.toRadians(originLat) + y / 6_371_000.0
        var dLambda = x / (6_371_000.0 * cos(phi))
        val h = 1e-7
        repeat(30) {
            val (fx, fy) = forward(phi, dLambda, m0, ellipsoid)
            val rx = x - fx
            val ry = y - fy
            if (hypot(rx, ry) < 1e-7) return LatLon(Math.toDegrees(phi), centralMeridian + Math.toDegrees(dLambda))
            val (px, py) = forward(phi + h, dLambda, m0, ellipsoid)
            val (lx, ly) = forward(phi, dLambda + h, m0, ellipsoid)
            val a = (px - fx) / h
            val b = (lx - fx) / h
            val c = (py - fy) / h
            val d = (ly - fy) / h
            val det = a * d - b * c
            check(abs(det) > 1e-9) { "Polyconic solution is singular" }
            phi += (rx * d - ry * b) / det
            dLambda += (ry * a - rx * c) / det
        }
        error("Polyconic solution did not converge")
    }
}
