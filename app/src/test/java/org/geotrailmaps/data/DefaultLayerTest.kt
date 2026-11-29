package org.geotrailmaps.data

import org.geotrailmaps.geo.LatLon
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DefaultLayerTest {
    private val imported = FeatureLayer(name = "Hike", color = 0)

    @Test
    fun drawnFeaturesAreInTheDefaultLayer() {
        val f = Feature(type = FeatureType.POINT, name = "Point 1", points = listOf(LatLon(1.0, 2.0)), color = 0)
        assertEquals(FeatureLayer.DEFAULT_ID, f.layerId)
    }

    @Test
    fun aMapGetsOneDefaultLayerFirst() {
        val data = MapFeatures(layers = listOf(imported)).withDefaultLayer()
        assertEquals(listOf(LayerKind.DEFAULT, LayerKind.IMPORTED), data.layers.map { it.kind })
        assertEquals(FeatureLayer.DEFAULT_ID, data.layers.first().id)
        // Only once.
        assertEquals(data, data.withDefaultLayer())
        // A row with its id saved by an older version doesn't make a second one.
        val stray = MapFeatures(layers = listOf(imported.copy(id = FeatureLayer.DEFAULT_ID), imported)).withDefaultLayer()
        assertEquals(listOf(LayerKind.DEFAULT, LayerKind.IMPORTED), stray.layers.map { it.kind })
    }

    @Test
    fun kmlPutsTheDefaultLayerAtTheTopLevel() {
        val data = MapFeatures(layers = listOf(imported)).withDefaultLayer()
        val mine = Feature(type = FeatureType.POINT, name = "Mine", points = listOf(LatLon(1.0, 2.0)), color = 0)
        val theirs = mine.copy(id = "t", name = "Theirs", layerId = imported.id)
        val out = FeatureExport.kml("Map", listOf(mine, theirs), data.layers)
        assertTrue(!out.contains("<name>My features</name>"))
        assertTrue(out.indexOf("<name>Mine</name>") < out.indexOf("<Folder><name>Hike</name>"))
        assertTrue(out.indexOf("<Folder><name>Hike</name>") < out.indexOf("<name>Theirs</name>"))
    }
}
