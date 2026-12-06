package org.geotrailmaps.data

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

// PathCast: what "Download trip" picks by default. A map (an off-map area especially) can
// hold several outings; the trip is the latest day's. Kept apart from upstream's files.

object TripSelection {
    /** Every time a feature carries: a point's time, a track's point times. */
    fun times(f: Feature): List<Long> =
        listOfNotNull(f.time) + (f.track?.takeIf { f.isTrack }?.times?.filterNotNull() ?: emptyList())

    /** The local day of the latest time among [features]; null if none has a time. */
    fun latestDay(features: List<Feature>, zone: ZoneId): LocalDate? =
        features.flatMap(::times).maxOrNull()?.let { Instant.ofEpochMilli(it).atZone(zone).toLocalDate() }

    /**
     * Ids of the features to leave unticked at first: those with times, none of them on [latestDay].
     * Features without any time (drawn lines and areas) stay ticked.
     */
    fun otherDays(features: List<Feature>, zone: ZoneId): Set<String> {
        val day = latestDay(features, zone) ?: return emptySet()
        return features.filter { f ->
            val ts = times(f)
            ts.isNotEmpty() && ts.none { Instant.ofEpochMilli(it).atZone(zone).toLocalDate() == day }
        }.map { it.id }.toSet()
    }

    /** The default title, also the file name: "Trip, Dec 5, 2026" for the latest day, else "Trip". */
    fun defaultName(features: List<Feature>, zone: ZoneId, locale: Locale): String =
        latestDay(features, zone)?.let { "Trip, " + DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).withLocale(locale).format(it) } ?: "Trip"
}
