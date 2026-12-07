package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale

/** The 2026-12-05 field walk: recorded into the off-map area made for the previous night's test. */
class TripSelectionTest {
    private val pacific = ZoneId.of("America/Los_Angeles")
    private val p = listOf(LatLon(37.0, -122.0), LatLon(37.001, -122.001))

    // Times from the walk's bundle: test points at 00:04 and 00:32 PST on Dec 4, walk 13:44-14:21 PST on Dec 5.
    private val testPoint = Feature(id = "test", type = FeatureType.POINT, name = "Carrilluon", points = p.take(1), color = 0, time = 1_796_371_471_821L)
    private val walkPoint = Feature(id = "walk-pt", type = FeatureType.POINT, name = "Point 3", points = p.take(1), color = 0, time = 1_796_507_219_492L)
    private val track = Feature(
        id = "track", type = FeatureType.LINE, name = "Track 5 Dec 13:44", points = p, color = 0,
        track = TrackData(listOf(1_796_507_043_000L, 1_796_509_264_000L), listOf(null, null)),
    )
    private val drawn = Feature(id = "drawn", type = FeatureType.LINE, name = "Drawn", points = p, color = 0)

    @Test
    fun theWalkDayIsPickedAndTheTestPointLeftOut() {
        val all = listOf(testPoint, walkPoint, track, drawn)
        assertEquals(LocalDate.of(2026, 12, 5), TripSelection.latestDay(all, pacific))
        assertEquals(setOf("test"), TripSelection.otherDays(all, pacific))
        assertEquals("Tour, Dec 5, 2026", TripSelection.defaultName(all, pacific, Locale.US))
    }

    @Test
    fun noTimesMeansNothingLeftOut() {
        assertNull(TripSelection.latestDay(listOf(drawn), pacific))
        assertEquals(emptySet<String>(), TripSelection.otherDays(listOf(drawn), pacific))
        assertEquals("Tour", TripSelection.defaultName(listOf(drawn), pacific, Locale.US))
    }
}
