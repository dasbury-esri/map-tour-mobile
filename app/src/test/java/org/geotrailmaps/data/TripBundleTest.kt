package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.io.File
import java.nio.file.Files
import java.util.zip.ZipInputStream
import javax.imageio.ImageIO

/**
 * PathCast trip bundle writer. Besides these checks, the test leaves a sample bundle at
 * app/build/test-output/trip-bundle-sample.trip.zip; CI validates it against the JSON Schemas
 * with the third-party jsonschema package and reads it with the publisher
 * (.github/workflows/pathcast-dev-apk.yml), so the Kotlin writer is checked by code it shares
 * nothing with.
 */
class TripBundleTest {
    private val t0 = 1_796_000_000_000L // 2026-11-30T00:53:20Z

    private fun jpeg(dir: File, name: String): File {
        val f = File(dir, name)
        ImageIO.write(BufferedImage(64, 48, BufferedImage.TYPE_INT_RGB), "jpg", f)
        return f
    }

    private fun sample(dir: File): Pair<List<Feature>, Map<String, File>> {
        val photo = jpeg(dir, "0b6c2c8e-5f0a-4c55-9d38-7f3f1d1f2a11.jpg")
        val stair = Feature(
            id = "3a1d6d7e-2b8c-4f5e-9a10-0c1d2e3f4a5b", type = FeatureType.POINT, name = "Trailhead \"stairs\"",
            notes = "Parking for 2–3 cars.\n\nIt's steep.", points = listOf(LatLon(39.4007, -123.5767)), color = 0,
            time = t0, photos = listOf(
                PointPhoto(photo.name, attribution = "photo: D. A.", alt = "A wooden staircase"),
                PointPhoto("gone.jpg"), // listed but its file was deleted: left out, counted
            ),
        )
        val textOnly = Feature(id = "imported-17", type = FeatureType.POINT, name = "Falls", points = listOf(LatLon(39.4050, -123.5790)), color = 0, time = t0 + 600_000)
        val track = Feature(
            type = FeatureType.LINE, name = "Walk", color = 0,
            points = listOf(LatLon(39.4007, -123.5767), LatLon(39.4010, -123.5770), LatLon(39.4020, -123.5780), LatLon(39.4030, -123.5785), LatLon(39.4040, -123.5788)),
            track = TrackData(
                times = listOf(t0, t0 + 10_000, null, t0 + 400_000, t0 + 410_000),
                elevations = listOf(120.0, 121.5, null, 130.0, 131.0),
                segmentStarts = listOf(3),
            ),
        )
        val stub = Feature(type = FeatureType.LINE, name = "Just started", color = 0, points = listOf(LatLon(39.0, -123.0)), track = TrackData(listOf(t0), listOf(null)))
        val area = Feature(type = FeatureType.AREA, name = "Meadow", color = 0, points = listOf(LatLon(39.40, -123.58), LatLon(39.41, -123.58), LatLon(39.41, -123.57)))
        return listOf(stair, textOnly, track, stub, area) to mapOf(photo.name to photo)
    }

    private fun entries(bytes: ByteArray): Map<String, ByteArray> {
        val out = linkedMapOf<String, ByteArray>()
        ZipInputStream(bytes.inputStream()).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                out[e.name] = z.readBytes()
            }
        }
        return out
    }

    @Test
    fun writesManifestPlacesLinesAndPhotos() {
        val dir = Files.createTempDirectory("trip-bundle").toFile()
        try {
            val (features, files) = sample(dir)
            val buf = ByteArrayOutputStream()
            val result = TripBundle.write(buf, "Chamberlain Creek", features, "PathCast", "0.9.17-test", "Jackson Forest.pdf", t0) { files[it] }
            assertEquals(TripBundle.Result(places = 2, lines = 2, photos = 1, missingPhotos = 1), result)

            val zip = entries(buf.toByteArray())
            assertEquals(setOf("manifest.json", "trip.geojson", "track.gpx", "photos/0b6c2c8e-5f0a-4c55-9d38-7f3f1d1f2a11.jpg"), zip.keys)
            assertTrue(zip.getValue("photos/0b6c2c8e-5f0a-4c55-9d38-7f3f1d1f2a11.jpg").contentEquals(files.values.single().readBytes()))

            val manifest = String(zip.getValue("manifest.json"))
            assertTrue(manifest, manifest.startsWith("""{"format":"trip-bundle","version":1,"title":"Chamberlain Creek","created":"2026-11-30T"""))
            assertTrue(manifest, manifest.contains(""""creator":{"name":"PathCast","version":"0.9.17-test"}"""))
            assertTrue(manifest, manifest.contains(""""map":{"name":"Jackson Forest.pdf"}"""))

            val geo = String(zip.getValue("trip.geojson"))
            // Escaped title and paragraphs; photo with credit and alt; the missing photo left out.
            assertTrue(geo, geo.contains(""""title":"Trailhead \"stairs\"","description":"Parking for 2–3 cars.\n\nIt's steep.""""))
            assertTrue(geo, geo.contains(""""photos":[{"path":"photos/0b6c2c8e-5f0a-4c55-9d38-7f3f1d1f2a11.jpg","attribution":"photo: D. A.","alt":"A wooden staircase"}]"""))
            assertFalse(geo, geo.contains("gone.jpg"))
            // A non-UUID id becomes a UUID, the same every time.
            assertTrue(geo, geo.contains(""""id":"${TripBundle.uuidFor("imported-17")}""""))
            assertEquals(TripBundle.uuidFor("imported-17"), TripBundle.uuidFor("imported-17"))
            // The paused track: two segments, times per vertex (null where unknown), elevations where known.
            assertTrue(geo, geo.contains(""""type":"MultiLineString","coordinates":[[[-123.5767,39.4007,120.0],[-123.577,39.401,121.5],[-123.578,39.402]],[[-123.5785,39.403,130.0],[-123.5788,39.404,131.0]]]"""))
            assertTrue(geo, geo.contains(""""kind":"track","name":"Walk","coordinateProperties":{"times":[["2026-11-30T00:53:20Z","2026-11-30T00:53:30Z",null],["2026-11-30T01:00:00Z","2026-11-30T01:00:10Z"]]}"""))
            // The one-point line has nothing to draw; the area is a closed ring.
            assertFalse(geo, geo.contains("Just started"))
            assertTrue(geo, geo.contains(""""type":"Polygon","coordinates":[[[-123.58,39.4],[-123.58,39.41],[-123.57,39.41],[-123.58,39.4]]]"""))

            val gpx = String(zip.getValue("track.gpx"))
            assertTrue(gpx, gpx.contains("<name>Falls</name>"))

            // The sample CI checks independently, with a stand-in map PDF so the manifest's map.pdf is checked too.
            val pdf = File(dir, "map.pdf").apply { writeBytes("%PDF-1.4\n% stand-in for the imported GeoPDF\n%%EOF\n".toByteArray()) }
            val withMap = ByteArrayOutputStream()
            val mapResult = TripBundle.write(withMap, "Chamberlain Creek", features, "PathCast", "0.9.17-test", "Jackson Forest.pdf", t0, pdf) { files[it] }
            assertEquals(TripBundle.Result(places = 2, lines = 2, photos = 1, missingPhotos = 1, mapPdf = true), mapResult)
            val mapZip = entries(withMap.toByteArray())
            assertTrue(mapZip.getValue("map.pdf").contentEquals(pdf.readBytes()))
            val mapManifest = String(mapZip.getValue("manifest.json"))
            assertTrue(mapManifest, mapManifest.contains(""""map":{"name":"Jackson Forest.pdf","pdf":"map.pdf"}"""))
            // A small real JPEG standing in for the picture of the map, with corners as the app writes them.
            val jpg = File(dir, "map.jpg").also { ImageIO.write(BufferedImage(40, 30, BufferedImage.TYPE_INT_RGB), "jpg", it) }
            val image = TripBundle.MapImage(jpg, 40, 30, LatLon(39.41, -123.58), LatLon(39.41, -123.55), LatLon(39.38, -123.55), LatLon(39.38, -123.58))
            val withImage = ByteArrayOutputStream()
            val imageResult = TripBundle.write(withImage, "Chamberlain Creek", features, "PathCast", "0.9.17-test", "Jackson Forest.pdf", t0, pdf, image) { files[it] }
            assertEquals(TripBundle.Result(places = 2, lines = 2, photos = 1, missingPhotos = 1, mapPdf = true, mapImage = true), imageResult)
            val imageZip = entries(withImage.toByteArray())
            assertTrue(imageZip.getValue("map.jpg").contentEquals(jpg.readBytes()))
            val imageManifest = String(imageZip.getValue("manifest.json"))
            assertTrue(imageManifest, imageManifest.contains(
                """"map":{"name":"Jackson Forest.pdf","pdf":"map.pdf","image":{"path":"map.jpg","width":40,"height":30,"corners":{"nw":[-123.58,39.41],"ne":[-123.55,39.41],"se":[-123.55,39.38],"sw":[-123.58,39.38]}}}""",
            ))
            File("build/test-output").apply { mkdirs() }.resolve("trip-bundle-sample.trip.zip").writeBytes(withImage.toByteArray())
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun escapesControlCharacters() {
        assertEquals("\"a\\u0001b\\tc\\\\d\"", TripBundle.str("a\u0001b\tc\\d"))
    }
}
