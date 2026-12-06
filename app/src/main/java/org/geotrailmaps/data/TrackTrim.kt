package org.geotrailmaps.data

/**
 * PathCast: cuts the ends off a recorded track (the walk to the trailhead, the minutes with the
 * phone in a pocket). The points outside the kept range are deleted from the track; there is no undo.
 */
object TrackTrim {
    /** The line [f] keeping only points [from]..[to] (both kept), with times, elevations and segment breaks to match. */
    fun trim(f: Feature, from: Int, to: Int): Feature {
        require(f.type == FeatureType.LINE) { "Only a line can be trimmed" }
        require(from >= 0 && from < to && to < f.points.size) { "Keep at least two points, inside the track: $from..$to of ${f.points.size}" }
        val t = f.track
        return f.copy(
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
}
