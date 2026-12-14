package org.geotrailmaps.data

import android.hardware.GeomagneticField
import org.geotrailmaps.geo.LatLon
import java.io.File
import java.io.OutputStream
import java.time.Instant
import java.util.UUID
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * PathCast: writes a trip bundle, version 1 (docs/trip-bundle-v1.md, schema/trip-bundle/), the
 * ZIP the publisher turns into an ArcGIS StoryMaps Map Tour:
 *   manifest.json, trip.geojson (places and lines), track.gpx (the same, as GPX), photos/, and
 *   optionally map.pdf, the field map's PDF exactly as imported (manifest map.pdf), and map.jpg,
 *   a picture of the map with its four corners (manifest map.image).
 * Points become places (name = title, notes = description, time, photos); lines and areas become
 * lines, a recorded line with times becoming a "track".
 *
 * JSON is written by hand, like the KML and GPX writers, so this runs in plain JVM unit tests.
 */
object TripBundle {
    const val FORMAT = "trip-bundle"
    const val VERSION = 1

    /** The field map as a JPEG, and where its corners are on the earth (WGS84): upper-left, upper-right, lower-right, lower-left. */
    class MapImage(val file: File, val width: Int, val height: Int, val nw: LatLon, val ne: LatLon, val se: LatLon, val sw: LatLon)

    /** What was written: photos included, and photos a point lists whose file is gone. */
    data class Result(val places: Int, val lines: Int, val photos: Int, val missingPhotos: Int, val mapPdf: Boolean = false, val mapImage: Boolean = false)

    fun write(
        out: OutputStream,
        title: String,
        features: List<Feature>,
        creatorName: String,
        creatorVersion: String,
        /** The field map the trip was on, for the manifest; null for none. */
        mapName: String? = null,
        now: Long = System.currentTimeMillis(),
        /** The field map's PDF, to carry in the bundle as map.pdf; null (or a missing file) for none. */
        mapPdf: File? = null,
        /** A picture of the field map with its corners, to carry as map.jpg; null (or a missing file) for none. */
        mapImage: MapImage? = null,
        /** The stored file for a photo's file name, or null if there isn't one. */
        photoFile: (String) -> File?,
    ): Result {
        var places = 0
        var lines = 0
        var missing = 0
        val photos = linkedMapOf<String, File>() // bundle path -> file
        val geojson = buildString {
            append("""{"type":"FeatureCollection","features":[""")
            var first = true
            fun feature(json: String) {
                if (!first) append(",")
                first = false
                append("\n").append(json)
            }
            for (f in features) {
                when (f.type) {
                    FeatureType.POINT -> {
                        val p = f.points.firstOrNull() ?: continue
                        val photoJson = f.photos.mapNotNull { ph ->
                            val file = photoFile(ph.file)?.takeIf { it.isFile }
                            if (file == null) {
                                missing++
                                return@mapNotNull null
                            }
                            val path = "photos/${ph.file}"
                            photos[path] = file
                            buildString {
                                append("""{"path":${str(path)}""")
                                if (ph.attribution.isNotBlank()) append(""","attribution":${str(ph.attribution.trim())}""")
                                if (ph.alt.isNotBlank()) append(""","alt":${str(ph.alt.trim())}""")
                                append("}")
                            }
                        }
                        val props = buildString {
                            append("""{"id":${str(uuidFor(f.id))},"kind":"place","title":${str(f.name)}""")
                            if (f.notes.isNotBlank()) append(""","description":${str(f.notes)}""")
                            f.time?.let { append(""","time":${str(iso(it))}""") }
                            if (photoJson.isNotEmpty()) append(""","photos":[${photoJson.joinToString(",")}]""")
                            append("}")
                        }
                        feature("""{"type":"Feature","geometry":{"type":"Point","coordinates":${position(p, null)}},"properties":$props}""")
                        places++
                    }
                    FeatureType.LINE -> {
                        // Index ranges of the segments with at least two points (GeoJSON needs two).
                        var start = 0
                        val ranges = f.segments.map { seg -> (start until start + seg.size).also { start += seg.size } }
                            .filter { it.count() >= 2 }
                        if (ranges.isEmpty()) continue
                        fun coords(r: IntRange) = r.joinToString(",", "[", "]") { position(f.points[it], f.track?.elevations?.getOrNull(it)) }
                        val times = f.track?.times?.takeIf { f.isTrack && it.any { t -> t != null } }
                        fun timeList(r: IntRange) = r.joinToString(",", "[", "]") { i -> times?.getOrNull(i)?.let { str(iso(it)) } ?: "null" }
                        val single = ranges.size == 1
                        val geometry = if (single) """{"type":"LineString","coordinates":${coords(ranges[0])}}"""
                        else """{"type":"MultiLineString","coordinates":${ranges.joinToString(",", "[", "]") { coords(it) }}}"""
                        val props = buildString {
                            append("""{"id":${str(uuidFor(f.id))},"kind":${str(if (times != null) "track" else "line")},"name":${str(f.name)}""")
                            if (times != null) {
                                val t = if (single) timeList(ranges[0]) else ranges.joinToString(",", "[", "]") { timeList(it) }
                                append(""","coordinateProperties":{"times":$t}""")
                            }
                            append("}")
                        }
                        feature("""{"type":"Feature","geometry":$geometry,"properties":$props}""")
                        lines++
                    }
                    FeatureType.AREA -> {
                        if (f.points.size < 3) continue
                        val ring = (f.points + f.points.first()).joinToString(",", "[", "]") { position(it, null) }
                        feature("""{"type":"Feature","geometry":{"type":"Polygon","coordinates":[$ring]},"properties":{"id":${str(uuidFor(f.id))},"kind":"area","name":${str(f.name)}}}""")
                        lines++
                    }
                }
            }
            append("\n]}\n")
        }
        val pdf = mapPdf?.takeIf { it.isFile }
        val image = mapImage?.takeIf { it.file.isFile && it.width > 0 && it.height > 0 }
        val manifest = buildString {
            append("""{"format":"$FORMAT","version":$VERSION,"title":${str(title)},"created":${str(iso(now))},""")
            append(""""creator":{"name":${str(creatorName)},"version":${str(creatorVersion.ifBlank { "unknown" })}}""")
            val map = listOfNotNull(
                mapName?.takeIf { it.isNotBlank() }?.let { """"name":${str(it)}""" },
                pdf?.let { """"pdf":"map.pdf"""" },
                image?.let {
                    """"image":{"path":"map.jpg","width":${it.width},"height":${it.height},"corners":{""" +
                        """"nw":${lonLat(it.nw)},"ne":${lonLat(it.ne)},"se":${lonLat(it.se)},"sw":${lonLat(it.sw)}}}"""
                },
            )
            if (map.isNotEmpty()) append(""","map":{${map.joinToString(",")}}""")
            // A photo may give the camera's direction from magnetic north; the publisher needs the difference here.
            magneticDeclination(features, now)?.let { append(""","magneticDeclination":${num(it)}""") }
            append("}\n")
        }
        ZipOutputStream(out).use { zip ->
            fun entry(name: String, bytes: ByteArray) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(bytes)
                zip.closeEntry()
            }
            entry("manifest.json", manifest.toByteArray())
            entry("trip.geojson", geojson.toByteArray())
            entry("track.gpx", FeatureExport.gpx(title, features).toByteArray())
            for ((path, file) in photos) {
                zip.putNextEntry(ZipEntry(path))
                file.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
            if (pdf != null) {
                zip.putNextEntry(ZipEntry("map.pdf"))
                pdf.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
            if (image != null) {
                zip.putNextEntry(ZipEntry("map.jpg"))
                image.file.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
        }
        return Result(places, lines, photos.size, missing, pdf != null, image != null)
    }

    /** The feature's id if it's a UUID; otherwise a UUID made from it, the same every time. */
    internal fun uuidFor(id: String): String =
        if (UUID_RE.matches(id)) id.lowercase() else UUID.nameUUIDFromBytes("pathcast:$id".toByteArray()).toString()

    private val UUID_RE = Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

    private fun position(p: org.geotrailmaps.geo.LatLon, elevation: Double?): String =
        if (elevation != null && elevation.isFinite()) "[${num(p.lon)},${num(p.lat)},${num(elevation)}]" else "[${num(p.lon)},${num(p.lat)}]"

    private fun lonLat(p: LatLon): String = "[${num(p.lon)},${num(p.lat)}]"

    /** A JSON number; Kotlin's own Double text ("1.0E-5") is valid JSON too. */
    private fun num(d: Double): String = d.toString()

    /** Degrees east from true to magnetic north at the trip's first position; null without one (or off a phone). */
    private fun magneticDeclination(features: List<Feature>, now: Long): Double? {
        val at = features.firstNotNullOfOrNull { it.points.firstOrNull() } ?: return null
        return runCatching { GeomagneticField(at.lat.toFloat(), at.lon.toFloat(), 0f, now).declination.toDouble() }
            .getOrNull()?.takeIf { it.isFinite() }
    }

    /** RFC 3339 in UTC ("2026-12-04T07:01:36.123Z"). */
    private fun iso(millis: Long): String = Instant.ofEpochMilli(millis).toString()

    /** A JSON string literal. */
    internal fun str(s: String): String = buildString {
        append('"')
        for (c in s) when {
            c == '"' -> append("\\\"")
            c == '\\' -> append("\\\\")
            c == '\n' -> append("\\n")
            c == '\r' -> append("\\r")
            c == '\t' -> append("\\t")
            c < ' ' || c == ' ' || c == ' ' -> append("\\u%04x".format(c.code))
            else -> append(c)
        }
        append('"')
    }
}
