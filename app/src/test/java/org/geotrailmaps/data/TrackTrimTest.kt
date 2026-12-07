package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class TrackTrimTest {
    private val points = (0..7).map { LatLon(39.0 + it * 0.001, -123.0) }
    private val track = Feature(
        id = "t", type = FeatureType.LINE, name = "Walk", points = points, color = 0, notes = "n",
        track = TrackData(
            times = (0..7).map { 1000L * it }, elevations = (0..7).map { 100.0 + it },
            durationMillis = 7000, ascent = 7.0, segmentStarts = listOf(2, 5),
        ),
    )

    @Test
    fun keepsTheRangeAndRealignsEverything() {
        val t = TrackTrim.trim(track, 1, 6)
        assertEquals(points.subList(1, 7), t.points)
        assertEquals((1..6).map { 1000L * it }, t.track!!.times)
        assertEquals((1..6).map { 100.0 + it }, t.track!!.elevations)
        // Breaks were before points 2 and 5; they are now before points 1 and 4.
        assertEquals(listOf(1, 4), t.track!!.segmentStarts)
        assertEquals(listOf(1, 3, 2), t.segments.map { it.size })
        // The whole-walk totals aren't kept (they'd be wrong); the time is worked out again from the times.
        assertNull(t.track!!.durationMillis)
        assertNull(t.track!!.ascent)
        // Segments hold times {1000}, {2000..4000} and {5000, 6000}: 0 + 2000 + 1000 ms.
        assertEquals(3000L, t.track!!.resumeMillis)
        assertTrue(t.isTrack)
        // The rest of the feature is untouched.
        assertEquals(track.copy(points = t.points, track = t.track, untrimmed = t.untrimmed), t)
    }

    @Test
    fun undoPutsBackTheWholeTrackAsItWas() {
        val t = TrackTrim.trim(track, 1, 6)
        assertTrue(TrackTrim.canUndo(t))
        assertEquals(2, TrackTrim.undoCount(t))
        assertEquals(track, TrackTrim.undo(t)) // points, times, elevations, break points, moving time and climb
    }

    @Test
    fun undoKeepsEditsMadeSinceTheTrim() {
        val t = TrackTrim.trim(track, 1, 6).copy(name = "Renamed", notes = "later", color = 7)
        assertEquals(track.copy(name = "Renamed", notes = "later", color = 7), TrackTrim.undo(t))
    }

    @Test
    fun trimmingAgainStillUndoesToTheOriginal() {
        val once = TrackTrim.trim(track, 1, 6)
        val twice = TrackTrim.trim(once, 1, 4) // original points 2..5
        assertEquals(points.subList(2, 6), twice.points)
        assertEquals(4, TrackTrim.undoCount(twice)) // 8 points before, 4 kept
        assertEquals(track, TrackTrim.undo(twice))
    }

    @Test
    fun anUntrimmedTrackHasNothingToUndo() {
        assertTrue(!TrackTrim.canUndo(track))
        assertEquals(0, TrackTrim.undoCount(track))
    }

    @Test
    fun aTrackThatChangedAfterTheTrimCannotBeUndone() {
        val t = TrackTrim.trim(track, 1, 6)
        val continued = t.copy(points = t.points + LatLon(40.0, -123.0))
        assertTrue(!TrackTrim.canUndo(continued))
        try {
            TrackTrim.undo(continued)
            fail("undo of a changed track")
        } catch (e: IllegalArgumentException) {
            // expected
        }
    }

    @Test
    fun aBreakAtTheNewEndsIsDropped() {
        // Keeping 2..5: breaks at 2 (new first point) and 5 (new last point) have nothing on one side.
        val t = TrackTrim.trim(track, 2, 5)
        assertEquals(emptyList<Int>(), t.track!!.segmentStarts)
        assertEquals(1, t.segments.size)
    }

    @Test
    fun trimsFromEitherEndAlone() {
        assertEquals(points.subList(3, 8), TrackTrim.trim(track, 3, 7).points)
        assertEquals(points.subList(0, 4), TrackTrim.trim(track, 0, 3).points)
        assertEquals(listOf(2), TrackTrim.trim(track, 0, 3).track!!.segmentStarts)
    }

    @Test
    fun untimedPartsStayEmpty() {
        val bare = track.copy(track = TrackData(times = (0..7).map { 1000L * it }, elevations = emptyList()))
        assertEquals(emptyList<Double?>(), TrackTrim.trim(bare, 1, 4).track!!.elevations)
        assertEquals(4, TrackTrim.trim(bare, 1, 4).track!!.times.size)
    }

    @Test
    fun refusesRangesThatLeaveNoLine() {
        for ((a, b) in listOf(3 to 3, 4 to 2, -1 to 3, 0 to 8)) {
            try {
                TrackTrim.trim(track, a, b)
                fail("$a..$b")
            } catch (e: IllegalArgumentException) {
                // expected
            }
        }
    }
}
