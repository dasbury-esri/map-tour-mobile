package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

/** The values are from answers the Forest Service's index gave on 2026-12-13, south of Yosemite Valley. */
class UsfsTopoTest {
    private fun feature(name: String, id: Double, south: Double, west: Double) = mapOf(
        "attributes" to mapOf("cell_name" to name, "state_alpha" to "CA", "secoord" to id),
        "geometry" to mapOf(
            "rings" to listOf(
                listOf(listOf(west, south), listOf(west, south + 0.125), listOf(west + 0.125, south + 0.125), listOf(west, south)),
            ),
        ),
    )

    private val answer = mapOf(
        "features" to listOf(feature("Timber Knob", 3.73011915E8, 37.5, -119.375), feature("Sing Peak", 3.73011922E8, 37.5, -119.5)),
    )

    @Test
    fun theQuadYouAreOnComesFirstWithItsDownloadAddress() {
        val quads = UsfsTopo.pick(answer, LatLon(37.56, -119.45))
        assertEquals(listOf("Sing Peak, CA", "Timber Knob, CA"), quads.map { it.name })
        assertEquals("USFS Sing Peak, CA", quads.first().mapName)
        assertEquals(
            "https://data.fs.usda.gov/geodata/rastergateway/downloadMap.php?mapID=373011922&mapType=pdf&seriesType=FSTopo",
            quads.first().url,
        )
        assertEquals(LatLonBox(37.5, -119.5, 37.625, -119.375), quads.first().box)
    }

    @Test
    fun anErrorAnswerIsNotAnEmptyResult() {
        assertThrows(IllegalStateException::class.java) { UsfsTopo.pick(mapOf("error" to mapOf("code" to 400)), LatLon(0.0, 0.0)) }
    }

    @Test
    fun onlyQuadsWithAMapAreAskedForAndThePlaceIsRounded() {
        val url = UsfsTopo.queryUrl(LatLon(37.56123, -119.45321))
        assertEquals(true, url.contains("geometry=-119.52,37.49,-119.38,37.63&"))
        assertEquals(true, url.contains("&where=vintage%3E0&"))
    }
}
