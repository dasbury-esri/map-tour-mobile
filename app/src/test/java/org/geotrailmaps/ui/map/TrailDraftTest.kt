package org.geotrailmaps.ui.map

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TrailDraftTest {
    private fun pt(i: Int) = TrailPoint(LatLon(i.toDouble(), 0.0), joined = false)

    @Test
    fun drawnTrailsCountOnceLongEnoughAndUndoGoesBackIntoTheLastOne() {
        val one = TrailDraft().add(pt(1))
        assertEquals(0, one.count)
        // Too short to be a line: set aside as nothing.
        assertEquals(0, one.next().finished.size)
        val two = one.add(pt(2))
        assertEquals(1, two.count)
        val next = two.next()
        assertEquals(listOf(listOf(pt(1), pt(2))), next.finished)
        assertTrue(next.drawing.isEmpty())
        val back = next.undo(drawMode = true)
        assertEquals(listOf(pt(1), pt(2)), back.drawing)
        assertTrue(back.finished.isEmpty())
        assertEquals(listOf(pt(1)), back.undo(drawMode = true).drawing)
        assertFalse(TrailDraft().canUndo(drawMode = true))
    }

    @Test
    fun undoReversesPicksInOrder() {
        val a = TrailDraft().togglePick(3).togglePick(5)
        assertEquals(listOf(3, 5), a.picked)
        assertEquals(5, a.lastPicked)
        val all = a.pickAll(listOf(3, 7, 8))
        assertEquals(listOf(3, 5, 7, 8), all.picked)
        // Undoing "pick all" removes only what it added.
        assertEquals(listOf(3, 5), all.undo(drawMode = false).picked)
        val unpicked = a.togglePick(3)
        assertEquals(listOf(5), unpicked.picked)
        val repicked = unpicked.undo(drawMode = false)
        assertEquals(setOf(3, 5), repicked.picked.toSet())
        assertEquals(5, repicked.lastPicked)
        val empty = repicked.undo(drawMode = false).undo(drawMode = false)
        assertTrue(empty.picked.isEmpty())
        assertEquals(null, empty.lastPicked)
        assertFalse(empty.canUndo(drawMode = false))
        // Drawing and picking have their own undo.
        assertFalse(a.canUndo(drawMode = true))
    }
}
