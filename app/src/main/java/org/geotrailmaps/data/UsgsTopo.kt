package org.geotrailmaps.data

import org.geotrailmaps.geo.Geodesy
import org.geotrailmaps.geo.LatLon
import java.util.Locale

// PathCast: finding US Topo quads with the USGS National Map's download interface (TNM Access).

/** One quad, in its newest edition. [mapName] is what it is called in My Maps. */
data class UsgsQuad(val name: String, val year: String, val bytes: Long, val url: String, val box: LatLonBox) {
    val mapName = "USGS $name $year".replace(Regex("[^A-Za-z0-9 ,.'()-]"), " ")
}

object UsgsTopo {
    private const val ENDPOINT = "https://tnmaccess.nationalmap.gov/api/v1/products"
    /** Degrees searched each side: a quad is 0.125 across, so this takes in the neighbors too. */
    private const val AROUND = 0.07

    /** The place is rounded to 0.01 degree (about 1 km) before it is sent. */
    fun queryUrl(at: LatLon): String {
        val lat = Math.round(at.lat * 100) / 100.0
        val lon = Math.round(at.lon * 100) / 100.0
        val box = String.format(Locale.US, "%.2f,%.2f,%.2f,%.2f", lon - AROUND, lat - AROUND, lon + AROUND, lat + AROUND)
        return "$ENDPOINT?datasets=US%20Topo&bbox=$box&max=200&outputFormat=JSON"
    }

    /**
     * The quads in an answer's "items", one per footprint (the newest edition): the one [at] is on first,
     * then by the distance to their middles. Entries without what a download needs are left out.
     */
    fun pick(items: List<Map<String, Any?>>, at: LatLon): List<UsgsQuad> = items.mapNotNull(::edition)
        .groupBy { (_, q) -> q.box }
        .map { (_, editions) -> editions.maxBy { (date, _) -> date }.second }
        .sortedWith(compareBy({ !contains(it.box, at) }, { Geodesy.distance(at, middle(it.box)) }))

    private fun edition(item: Map<String, Any?>): Pair<String, UsgsQuad>? {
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
        return date to UsgsQuad(name, date.take(4), (item["sizeInBytes"] as? Number)?.toLong() ?: 0, url, box)
    }

    private fun contains(b: LatLonBox, p: LatLon) = p.lat in b.south..b.north && p.lon in b.west..b.east

    private fun middle(b: LatLonBox) = LatLon((b.south + b.north) / 2, (b.west + b.east) / 2)
}
