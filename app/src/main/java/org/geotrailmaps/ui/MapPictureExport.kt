package org.geotrailmaps.ui

import android.graphics.Bitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.geotrailmaps.data.TripBundle
import org.geotrailmaps.geo.GeoReference
import org.geotrailmaps.geo.MapPicture
import org.geotrailmaps.render.PdfPageRenderer
import java.io.File

/** Why a trip has no map picture, for the message after the export; null when it has one. */
enum class NoMapPicture(val message: String) {
    OLD_DATUM("The map's picture wasn't included: this map uses an older datum and would sit about 100 m off."),
    RENDER_FAILED("The map's picture wasn't included: the PDF couldn't be drawn at that size."),
}

/**
 * Draws the map's first page into [file] as a JPEG, at most [MapPicture]'s size, and returns it with
 * its four corners; null if the renderer couldn't draw it (it may stop on a very large page). A map
 * on an older datum is refused: its corners wouldn't be WGS84 and the picture would sit off the map.
 * Blocks while rendering: call it off the main thread.
 */
suspend fun renderMapPicture(renderer: PdfPageRenderer, geo: GeoReference, file: File): Pair<TripBundle.MapImage?, NoMapPicture?> {
    if (geo.oldDatum) return null to NoMapPicture.OLD_DATUM
    val size = MapPicture.size(renderer.width, renderer.height)
    val bitmap = renderer.render(0f, 0f, size.scale, size.widthPx, size.heightPx) ?: return null to NoMapPicture.RENDER_FAILED
    return withContext(Dispatchers.IO) {
        try {
            val written = file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 85, it) }
            if (!written) return@withContext null to NoMapPicture.RENDER_FAILED
            val corners = MapPicture.corners(geo, size)
            TripBundle.MapImage(file, size.widthPx, size.heightPx, corners[0], corners[1], corners[2], corners[3]) to null
        } catch (e: Exception) {
            null to NoMapPicture.RENDER_FAILED
        } finally {
            bitmap.recycle()
        }
    }
}
