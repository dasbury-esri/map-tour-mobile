package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Test

/** The values are from an answer USGS gave on 2026-12-13 for Yosemite Valley. */
class UsgsTopoTest {
    private fun item(title: String, date: String, south: Double, url: String) = mapOf(
        "title" to title, "publicationDate" to date, "sizeInBytes" to 1000, "downloadURL" to url,
        "boundingBox" to mapOf("minX" to -119.625, "maxX" to -119.5, "minY" to south, "maxY" to south + 0.125),
    )

    private val items = listOf(
        item("US Topo 7.5-minute map for Yosemite Falls, CA", "2021-12-06", 37.75, "https://example.org/y2021.pdf"),
        item("US Topo 7.5-minute map for Half Dome, CA", "2021-12-29", 37.625, "https://example.org/h2021.pdf"),
        item("US Topo 7.5-minute map for Half Dome, CA", "2026-07-21", 37.625, "https://example.org/h2026.pdf"),
        item("USGS US Topo 7.5-minute map for Yosemite Falls, CA 2012", "2012-03-06", 37.75, "https://example.org/y2012.pdf"),
    )

    @Test
    fun newestEditionOfEachQuadWithTheOneYouAreOnFirst() {
        val quads = UsgsTopo.pick(mapOf("items" to items), LatLon(37.74, -119.59))
        assertEquals(listOf("Half Dome, CA", "Yosemite Falls, CA"), quads.map { it.name })
        assertEquals(listOf("2026", "2021"), quads.map { it.detail })
        assertEquals("USGS Half Dome, CA 2026", quads.first().mapName)
    }

    @Test
    fun oldTitlesLoseTheirPrefixAndYear() =
        assertEquals("Yosemite Falls, CA", UsgsTopo.pick(mapOf("items" to items.takeLast(1)), LatLon(37.8, -119.6)).single().name)

    @Test
    fun anythingButAnHttpsPdfIsLeftOut() =
        assertEquals(0, UsgsTopo.pick(mapOf("items" to listOf(item("x map for Y", "2020-01-01", 0.0, "http://example.org/a.pdf"))), LatLon(0.0, 0.0)).size)

    @Test
    fun thePlaceIsRoundedBeforeItIsSent() = assertEquals(
        "https://tnmaccess.nationalmap.gov/api/v1/products?datasets=US%20Topo&bbox=-119.66,37.67,-119.52,37.81&max=200&outputFormat=JSON",
        UsgsTopo.queryUrl(LatLon(37.73912, -119.59234)),
    )
}
