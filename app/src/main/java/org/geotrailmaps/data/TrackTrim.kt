package org.geotrailmaps.data

/**
 * PathCast: cuts the ends off a recorded track (the walk to the trailhead, the minutes with the
 * phone in a pocket). The track keeps the whole walk as it was ([Feature.untrimmed]) so a trim can be undone
 * later; exports and everything else use only the kept part.
 */
object TrackTrim {
    /** The line [f] keeping only points [from]..[to] (both kept), with times, elevations and segment breaks to match. */
    fun trim(f: Feature, from: Int, to: Int): Feature {
        require(f.type == FeatureType.LINE) { "Only a line can be trimmed" }
        require(from >= 0 && from < to && to < f.points.size) { "Keep at least two points, inside the track: $from..$to of ${f.points.size}" }
        val t = f.track
        // What is put back by an undo is the track as it was before the first trim, so trimming again doesn't lose it.
        val before = f.untrimmed?.takeIf { canUndo(f) }
        return f.copy(
            untrimmed = if (before != null) Untrimmed(before.points, before.track, before.from + from) else Untrimmed(f.points, f.track, from),
            points = f.points.subList(from, to + 1).toList(),
            track = t?.let {
                TrackData(
                    times = if (it.times.isEmpty()) emptyList() else (from..to).map { i -> it.times.getOrNull(i) },
                    elevations = if (it.elevations.isEmpty()) emptyList() else (from..to).map { i -> it.elevations.getOrNull(i) },
                    // The moving time and the climb belong to the whole walk and can't be split, so they're worked out
                    // again from the times (the time) or left unknown (the climb) rather than kept wrong.
                    durationMillis = null,
                    ascent = null,
                    // A break at the new first or last point has nothing on one side of it.
                    segmentStarts = it.segmentStarts(f.points.size).filter { s -> s > from && s < to }.map { s -> s - from },
                )
            },
        )
    }

    /**
     * Whether [f] can be put back as it was before trimming: it has the earlier track, and its points are still
     * exactly the kept part of it. A track that has been continued or otherwise changed since can't, because
     * putting the old points back would lose that.
     */
    fun canUndo(f: Feature): Boolean {
        val u = f.untrimmed ?: return false
        val end = u.from + f.points.size
        return f.type == FeatureType.LINE && u.from >= 0 && end <= u.points.size && u.points.subList(u.from, end) == f.points
    }

    /** How many points [undo] puts back. */
    fun undoCount(f: Feature): Int = if (canUndo(f)) f.untrimmed!!.points.size - f.points.size else 0

    /** [f] as it was before it was trimmed (its name, notes and colour as they are now). */
    fun undo(f: Feature): Feature {
        require(canUndo(f)) { "Nothing to undo" }
        val u = f.untrimmed!!
        return f.copy(points = u.points, track = u.track, untrimmed = null)
    }
}
