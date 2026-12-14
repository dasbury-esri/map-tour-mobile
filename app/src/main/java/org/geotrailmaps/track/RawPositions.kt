package org.geotrailmaps.track

import android.content.Context
import android.location.Location
import org.geotrailmaps.data.gzip
import org.geotrailmaps.data.isGzipped
import org.geotrailmaps.data.readUnzipped
import org.geotrailmaps.data.writeBytesAtomically
import java.io.File
import java.io.RandomAccessFile

/**
 * Every Position GPS reports while a track records, kept in the track or not, with what GPS
 * said about it: accuracy, speed and bearing. A track's points are only the Positions that
 * passed the accuracy setting and the spacing rule; this keeps the rest too, so a track can
 * later be smoothed from all of them (or the file exported to try smoothing elsewhere).
 *
 * One CSV per track, `raw-positions/<track id>.csv`, appended to as it records, kept with the
 * track and removed some time after the track is deleted (see [removeUnused]). A continued
 * track carries on in the same file; one recorded before this existed has only the Positions
 * since. Writing is best effort: a failure here never affects the track.
 */
object RawPositions {
    /**
     * [segment] goes up by one at each start, resume or continue, so time between segments
     * wasn't recorded. [kept] says what the track did with the Position: [KEPT], or skipped as
     * [INACCURATE] (worse than the accuracy setting) or [TOO_CLOSE] (under the spacing rule).
     * Accuracies are Android's: the radius with a 68% chance of holding the true value.
     * Times are milliseconds since 1970 (UTC). A field GPS didn't report is empty.
     *
     * [provider] is where the Position came from: `fused` can mix in Wi-Fi and cell Positions,
     * `gps` is satellites only. `elapsed_ns` is the phone's clock since it started, which unlike
     * `time` never jumps. The satellite columns are from [Satellites], empty when no report was
     * near the Position's time (GPS wasn't in use, or reports stopped with the screen off).
     * The used count and strength come from the Position itself where it has them, which it can
     * even when batched; `satellites_from` says which: `position` or `report`. Visible satellites
     * only ever come from a report. `received_ns` is when the app got the Position, on the same
     * clock as `elapsed_ns`: well past it means the Position came in a batch (the screen was off).
     * Files written before these columns existed get them, empty, when their track carries on.
     */
    const val HEADER = "segment,time,lat,lon,accuracy_m,altitude_m,vertical_accuracy_m," +
        "speed_mps,speed_accuracy_mps,bearing_deg,bearing_accuracy_deg,kept," +
        "provider,elapsed_ns,satellites_used,satellites_visible,mean_cn0_used_dbhz,satellites_from,received_ns"

    const val KEPT = "yes"
    const val INACCURATE = "inaccurate"
    const val TOO_CLOSE = "too_close"

    private var dir: File? = null
    /** The track whose file [segment] counts in, and whether its next Position starts a new segment. */
    private var openId: String? = null
    private var segment = 0
    private var newSegment = false

    fun init(context: Context) {
        dir = File(context.filesDir, "raw-positions")
    }

    fun file(trackId: String): File? = dir?.let { File(it, "$trackId.csv") }

    /** Whether [trackId] has any raw Positions. */
    fun exists(trackId: String): Boolean = file(trackId)?.let(::hasRows) == true

    /**
     * Whether [f] has a line after its header (one in an older version's format can be shorter
     * than [HEADER]). Gzipped ones always do. Read once, as [compress] can replace it meanwhile.
     */
    private fun hasRows(f: File): Boolean = runCatching {
        f.inputStream().buffered().use { s ->
            s.mark(2)
            if (s.read() == 0x1f && s.read() == 0x8b) return@use true
            s.reset()
            val r = s.bufferedReader()
            r.readLine()
            !r.readLine().isNullOrEmpty()
        }
    }.getOrDefault(false)

    /** Call at each start or resume: the next Position begins a new segment. */
    fun startSegment() {
        newSegment = true
    }

    @Synchronized
    fun append(trackId: String, location: Location, kept: String, satellites: Satellites?, receivedNs: Long) {
        val f = file(trackId) ?: return
        runCatching {
            if (openId != trackId) {
                // First Position for this track since the app started, or since another track:
                // carry on after the segments already in its file (unzipped, if it was stopped).
                if (f.isGzipped()) f.writeBytesAtomically(f.readUnzipped())
                addColumns(f)
                openId = trackId
                val tail = tail(f)
                // A line cut short by the app being killed: end it, so the next starts afresh.
                if (tail.isNotEmpty() && !tail.endsWith("\n")) f.appendText("\n")
                segment = tail.trimEnd().substringAfterLast('\n').substringBefore(',').toIntOrNull()?.plus(1) ?: 0
                newSegment = false
            } else if (newSegment) {
                segment++
                newSegment = false
            }
            if (!f.isFile || f.length() == 0L) {
                f.parentFile?.mkdirs()
                f.writeText(HEADER + "\n")
            }
            f.appendText(line(segment, location, kept, satellites, receivedNs) + "\n")
        }
    }

    /** Gzips stopped tracks' files (see [gzip]), but [recording]'s; one carried on is unzipped as it records. */
    @Synchronized
    fun compress(recording: String?) {
        for (f in dir?.listFiles().orEmpty()) {
            val id = f.name.removeSuffix(".csv")
            if (!f.name.endsWith(".csv") || id == recording || f.isGzipped() || !hasRows(f)) continue
            val modified = f.lastModified() // kept: Android's backup takes the newest first
            runCatching { f.writeBytesAtomically(gzip(f.readBytes())); f.setLastModified(modified) }
            if (openId == id) openId = null
        }
    }

    /** The track was saved under a new id: its raw Positions follow it. */
    fun rename(from: String, to: String) {
        if (from == to) return
        val a = file(from) ?: return
        val b = file(to) ?: return
        if (a.isFile && !b.exists()) a.renameTo(b)
        if (openId == from) openId = to
    }

    fun delete(trackId: String) {
        file(trackId)?.delete()
        if (openId == trackId) openId = null
    }

    /**
     * Deletes the files of tracks that are gone: those [isStored] says aren't anywhere, other
     * than [recording]. Files changed in the last day are left alone, so one whose track is
     * still being written (or moved between layers) is never caught in between. Reads storage.
     */
    fun removeUnused(recording: String?, isStored: (String) -> Boolean) {
        val old = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
        dir?.listFiles()?.forEach { f ->
            val id = f.name.removeSuffix(".csv")
            if (f.name.endsWith(".csv") && id != recording && f.lastModified() < old && !isStored(id)) f.delete()
        }
    }

    internal fun line(segment: Int, l: Location, kept: String, report: Satellites?, receivedNs: Long): String {
        val own = satellitesOf(l)
        val s = own ?: report
        return listOf(
            segment, l.time, l.latitude, l.longitude,
            l.accuracy.takeIf { l.hasAccuracy() },
            l.altitude.takeIf { l.hasAltitude() },
            l.verticalAccuracyMeters.takeIf { l.hasVerticalAccuracy() },
            l.speed.takeIf { l.hasSpeed() },
            l.speedAccuracyMetersPerSecond.takeIf { l.hasSpeedAccuracy() },
            l.bearing.takeIf { l.hasBearing() },
            l.bearingAccuracyDegrees.takeIf { l.hasBearingAccuracy() },
            kept,
            l.provider,
            l.elapsedRealtimeNanos,
            s?.used,
            report?.visible,
            s?.meanCn0Used,
            when (s) { null -> null; own -> "position"; else -> "report" },
            receivedNs,
        ).joinToString(",") { it?.toString() ?: "" }
    }

    /**
     * A file written with fewer columns, by an older version: gets today's [HEADER], and empty
     * fields on its lines for the columns they don't have, so every line has the same number.
     */
    private fun addColumns(f: File) {
        if (!f.isFile) return
        val header = f.bufferedReader().use { it.readLine() } ?: return
        if (header == HEADER || !HEADER.startsWith(header)) return
        val pad = ",".repeat(HEADER.count { it == ',' } - header.count { it == ',' })
        val lines = f.readText().split('\n').drop(1).ifEmpty { listOf("") } // just a header, its newline cut off
        // The last element is empty after a final newline, or a line cut short when the app was
        // killed: left as it is either way, as a cut line is short of more than these columns.
        val padded = lines.dropLast(1).map { it + pad } + lines.last()
        f.writeBytesAtomically((listOf(HEADER) + padded).joinToString("\n").toByteArray())
    }

    /** The end of [f], so its last line can be read without reading a long file whole. */
    private fun tail(f: File): String {
        if (!f.isFile) return ""
        return RandomAccessFile(f, "r").use { r ->
            val n = minOf(r.length(), 1024L).toInt()
            r.seek(r.length() - n)
            String(ByteArray(n).also { r.readFully(it) }, Charsets.UTF_8)
        }
    }
}
