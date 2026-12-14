package org.geotrailmaps.track

import android.location.GnssStatus
import android.location.Location

/**
 * What GPS said about the satellites at one moment, for [RawPositions]: how many it used for
 * the Position and how many it could see, and how strong the used signals were. Few satellites
 * or weak signals point to a bad Position better than its accuracy does.
 *
 * Comes from a satellite report ([satellites]), or from the Position itself
 * ([satellitesOf], which has no [visible]). [at] is when, on the
 * [android.os.SystemClock.elapsedRealtime] clock. A satellite sending on two frequencies
 * (L1 and L5) counts once in a report. [meanCn0Used] is the used signals' average strength in
 * dB-Hz (about 20 is weak, 40 and up is open sky). A value it didn't have is null.
 */
data class Satellites(val at: Long, val used: Int?, val visible: Int?, val meanCn0Used: Float?)

/**
 * What Android's GPS code puts on a Position: the satellites used and their average strength
 * (extras `satellites` and `meanCn0`). Not every phone or provider does; null when it has neither.
 */
fun satellitesOf(location: Location): Satellites? {
    val extras = location.extras ?: return null
    @Suppress("DEPRECATION") // the type isn't documented, so read whichever number it is
    fun number(key: String) = extras.get(key) as? Number
    val used = number("satellites")?.toInt()
    val cn0 = number("meanCn0")?.toFloat()
    if (used == null && cn0 == null) return null
    return Satellites(at = location.elapsedRealtimeMillis, used = used, visible = null, meanCn0Used = cn0)
}

fun satellites(status: GnssStatus, at: Long): Satellites {
    val all = (0 until status.satelliteCount)
    val used = all.filter(status::usedInFix)
    fun distinct(signals: List<Int>) = signals.map { status.getConstellationType(it) to status.getSvid(it) }.toSet().size
    return Satellites(
        at = at,
        used = distinct(used),
        visible = distinct(all.toList()),
        meanCn0Used = used.map(status::getCn0DbHz).takeIf { it.isNotEmpty() }?.average()?.toFloat(),
    )
}

/** How far apart a report and a Position can be and still be taken as the same moment: reports come about once a second. */
const val SATELLITES_MATCH_MS = 1_500L

/** The report nearest [at], if one is within [SATELLITES_MATCH_MS]. */
fun List<Satellites>.near(at: Long): Satellites? =
    minByOrNull { kotlin.math.abs(it.at - at) }?.takeIf { kotlin.math.abs(it.at - at) <= SATELLITES_MATCH_MS }
