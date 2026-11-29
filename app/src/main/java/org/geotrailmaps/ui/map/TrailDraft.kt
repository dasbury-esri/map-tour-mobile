package org.geotrailmaps.ui.map

/** Trails drawn or picked from the map's lines, not yet confirmed. Each change gives a new draft. */
data class TrailDraft(
    /** The trail being drawn. */
    val drawing: List<TrailPoint> = emptyList(),
    /** Trails drawn before it. */
    val finished: List<List<TrailPoint>> = emptyList(),
    /** Indices in [MapLines.lines]. */
    val picked: List<Int> = emptyList(),
    val lastPicked: Int? = null,
    /** Each change to [picked], for Undo. */
    private val pickUndo: List<PickChange> = emptyList(),
) {
    data class PickChange(val added: Boolean, val lines: List<Int>)

    val count get() = finished.size + (if (drawing.size >= 2) 1 else 0) + picked.size

    fun canUndo(drawMode: Boolean) = if (drawMode) drawing.isNotEmpty() || finished.isNotEmpty() else pickUndo.isNotEmpty()

    fun add(p: TrailPoint) = copy(drawing = drawing + p)

    /** Sets [drawing] aside, if it's long enough to be a line. */
    fun next() = copy(finished = if (drawing.size >= 2) finished + listOf(drawing) else finished, drawing = emptyList())

    fun togglePick(i: Int): TrailDraft {
        val add = i !in picked
        return copy(picked = if (add) picked + i else picked - i, pickUndo = pickUndo + PickChange(add, listOf(i)), lastPicked = i)
    }

    fun pickAll(lines: List<Int>): TrailDraft {
        val added = lines.filter { it !in picked }
        return copy(picked = picked + added, pickUndo = pickUndo + PickChange(true, added))
    }

    /** Lines drawn like the last one picked, that can still be picked. */
    fun likeLast(lines: MapLines, used: Set<Int>): List<Int>? =
        lastPicked?.let { i -> lines.byStyle.getValue(lines.lines[i].style).filter { it !in used } }

    fun likeLastAllPicked(lines: MapLines, used: Set<Int>): Boolean? =
        lastPicked?.let { i -> lines.byStyle.getValue(lines.lines[i].style).all { it in picked || it in used } }

    fun undo(drawMode: Boolean): TrailDraft = when {
        drawMode && drawing.isNotEmpty() -> copy(drawing = drawing.dropLast(1))
        // Back into the last trail.
        drawMode -> finished.lastOrNull()?.let { copy(drawing = it, finished = finished.dropLast(1)) } ?: this
        else -> pickUndo.lastOrNull()?.let { c ->
            val rest = pickUndo.dropLast(1)
            copy(
                picked = if (c.added) picked - c.lines.toSet() else picked + c.lines.filter { it !in picked },
                pickUndo = rest,
                lastPicked = rest.lastOrNull()?.lines?.lastOrNull(),
            )
        } ?: this
    }
}
