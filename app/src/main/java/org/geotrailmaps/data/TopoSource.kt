package org.geotrailmaps.data

import org.geotrailmaps.geo.Geodesy
import org.geotrailmaps.geo.LatLon
import java.util.Locale

/** One quad offered for download. [mapName] is what it is called in My Maps; [bytes] is 0 when not known. */
data class TopoQuad(val name: String, val detail: String, val bytes: Long, val url: String, val box: LatLonBox, val mapName: String)

/** A publisher of topographic quads that can be searched around a place. */
interface TopoSource {
    /** Names it in the Import maps menu and heads its screen. */
    val title: String
    /** What the maps are, and what a search sends to whom. */
    val about: String
    val nothingThere: String

    /** The search request for the quads around [at]. The place is rounded to 0.01 degree (about 1 km) before it is sent. */
    fun queryUrl(at: LatLon): String

    /** The quads in an answer, the one [at] is on first. Throws if the answer isn't a search result. */
    fun pick(answer: Map<String, Any?>, at: LatLon): List<TopoQuad>
}

val TOPO_SOURCES: List<TopoSource> = listOf(UsgsTopo, UsfsTopo)

/** Degrees searched each side: a quad is 0.125 across, so this takes in the neighbors too. */
private const val AROUND = 0.07

/** "west,south,east,north" around [at], rounded first so the exact place isn't sent. */
internal fun searchBox(at: LatLon): String {
    val lat = Math.round(at.lat * 100) / 100.0
    val lon = Math.round(at.lon * 100) / 100.0
    return String.format(Locale.US, "%.2f,%.2f,%.2f,%.2f", lon - AROUND, lat - AROUND, lon + AROUND, lat + AROUND)
}

/** [text] with only what is safe in a file name. */
internal fun topoMapName(text: String) = text.replace(Regex("[^A-Za-z0-9 ,.'()-]"), " ")

/** The quad [at] is on first, then by the distance to their middles. */
internal fun List<TopoQuad>.nearestFirst(at: LatLon): List<TopoQuad> = sortedWith(
    compareBy(
        { !(at.lat in it.box.south..it.box.north && at.lon in it.box.west..it.box.east) },
        { Geodesy.distance(at, LatLon((it.box.south + it.box.north) / 2, (it.box.west + it.box.east) / 2)) },
    ),
)
