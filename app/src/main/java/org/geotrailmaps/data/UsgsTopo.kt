package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon

/** US Topo quads, found with the USGS National Map's download interface (TNM Access). One per footprint, newest edition. */
object UsgsTopo : TopoSource {
    private const val ENDPOINT = "https://tnmaccess.nationalmap.gov/api/v1/products"

    override val title = "USGS topo maps"
    override val about = "US Topo quads of the United States, from the USGS National Map. Searching sends the place, " +
        "rounded to about 1 km, to USGS."
    override val nothingThere = "No US Topo maps there."

    override fun queryUrl(at: LatLon) = "$ENDPOINT?datasets=US%20Topo&bbox=${searchBox(at)}&max=200&outputFormat=JSON"

    override fun pick(answer: Map<String, Any?>, at: LatLon): List<TopoQuad> =
        (answer["items"] as? List<*> ?: error("No items in the answer"))
            .mapNotNull { edition(it as? Map<*, *> ?: return@mapNotNull null) }
            .groupBy { (_, q) -> q.box }
            .map { (_, editions) -> editions.maxBy { (date, _) -> date }.second }
            .nearestFirst(at)

    /** An item with its publication date; null without what a download needs. */
    private fun edition(item: Map<*, *>): Pair<String, TopoQuad>? {
        val url = item["downloadURL"] as? String ?: return null
        if (!url.startsWith("https://") || !url.endsWith(".pdf", ignoreCase = true)) return null
        val date = item["publicationDate"] as? String ?: return null
        val corners = item["boundingBox"] as? Map<*, *> ?: return null
        fun edge(key: String) = (corners[key] as? Number)?.toDouble()
        val box = LatLonBox(edge("minY") ?: return null, edge("minX") ?: return null, edge("maxY") ?: return null, edge("maxX") ?: return null)
        // Titles differ between generations: "USGS US Topo 7.5-minute map for X, CA 2012", later without "USGS" and year.
        val name = (item["title"] as? String ?: return null)
            .substringAfter(" map for ")
            .replace(Regex("\\s+(19|20)\\d\\d$"), "")
        val year = date.take(4)
        return date to TopoQuad(name, year, (item["sizeInBytes"] as? Number)?.toLong() ?: 0, url, box, topoMapName("USGS $name $year"))
    }
}
