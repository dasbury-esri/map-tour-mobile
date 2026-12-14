package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon

/**
 * The Forest Service's current FSTopo quads. They are found in its public index layer (hosted on ArcGIS Online),
 * the one its map download page uses; only quads with National Forest land have a map (vintage above 0).
 */
object UsfsTopo : TopoSource {
    private const val INDEX = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/FSTopo_Index_GTAC/FeatureServer/0/query"
    private const val DOWNLOAD = "https://data.fs.usda.gov/geodata/rastergateway/downloadMap.php"

    override val title = "Forest Service topo maps"
    override val about = "FSTopo quads of National Forest lands, from the USDA Forest Service. Searching sends the place, " +
        "rounded to about 1 km, to the Forest Service's map index on ArcGIS Online."
    override val nothingThere = "No FSTopo maps there. They cover only National Forest lands."

    override fun queryUrl(at: LatLon) = "$INDEX?geometry=${searchBox(at)}&geometryType=esriGeometryEnvelope&inSR=4326" +
        "&where=vintage%3E0&outFields=cell_name,state_alpha,secoord&returnGeometry=true&outSR=4326&f=json"

    override fun pick(answer: Map<String, Any?>, at: LatLon): List<TopoQuad> =
        (answer["features"] as? List<*> ?: error("No features in the answer"))
            .mapNotNull { quad(it as? Map<*, *> ?: return@mapNotNull null) }
            .nearestFirst(at)

    private fun quad(feature: Map<*, *>): TopoQuad? {
        val attributes = feature["attributes"] as? Map<*, *> ?: return null
        val cell = attributes["cell_name"] as? String ?: return null
        // The map's number is a floating-point field: written as a whole number, never as 3.73E8.
        val id = (attributes["secoord"] as? Number)?.toLong() ?: return null
        val rings = (feature["geometry"] as? Map<*, *>)?.get("rings") as? List<*> ?: return null
        val corners = rings.flatMap { it as? List<*> ?: emptyList<Any>() }.mapNotNull { point ->
            val xy = point as? List<*> ?: return@mapNotNull null
            val lon = (xy.getOrNull(0) as? Number)?.toDouble() ?: return@mapNotNull null
            val lat = (xy.getOrNull(1) as? Number)?.toDouble() ?: return@mapNotNull null
            LatLon(lat, lon)
        }
        val box = LatLonBox.of(corners) ?: return null
        val name = listOfNotNull(cell, attributes["state_alpha"] as? String).joinToString(", ")
        return TopoQuad(name, "FSTopo", 0, "$DOWNLOAD?mapID=$id&mapType=pdf&seriesType=FSTopo", box, topoMapName("USFS $name"))
    }
}
