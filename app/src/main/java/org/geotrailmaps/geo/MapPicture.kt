package org.geotrailmaps.geo

import kotlin.math.floor
import kotlin.math.sqrt

/**
 * PathCast: the field map as a picture for a trip bundle (manifest map.image), because an ArcGIS
 * web map's media layer takes only a JPEG or PNG. This is the plain arithmetic; rendering lives in
 * ui/MapPictureExport.kt.
 *
 * The picture is the whole first page, drawn at [Size.scale] pixels per PDF point, and its four
 * corners are placed on the earth with the map's own [GeoReference].
 */
object MapPicture {
    /**
     * The most the isolated PDF worker will draw (render/PdfRenderService.kt rejects more than
     * 4096 a side or 8,000,000 pixels). Kept just under, and not raised: that limit is a safety boundary.
     */
    const val MAX_SIDE = 4096
    const val MAX_PIXELS = 7_900_000L

    /** Sharper than about 216 dpi is wasted on a phone-sized upload. */
    const val MAX_SCALE = 3f

    data class Size(val scale: Float, val widthPx: Int, val heightPx: Int)

    /** The picture size for a page of [pageWidth] x [pageHeight] points, within the worker's limits. */
    fun size(pageWidth: Int, pageHeight: Int): Size {
        require(pageWidth > 0 && pageHeight > 0) { "Empty page" }
        val scale = minOf(
            MAX_SCALE,
            MAX_SIDE.toFloat() / pageWidth,
            MAX_SIDE.toFloat() / pageHeight,
            sqrt(MAX_PIXELS.toDouble() / (pageWidth.toDouble() * pageHeight)).toFloat(),
        ) * 0.999f
        return Size(
            scale,
            floor(pageWidth * scale.toDouble()).toInt().coerceAtLeast(1),
            floor(pageHeight * scale.toDouble()).toInt().coerceAtLeast(1),
        )
    }

    /**
     * Where the picture's corners are, in the order upper-left, upper-right, lower-right,
     * lower-left. Taken from what was drawn (pixels / scale), not the page's nominal size,
     * which is a whole number of points and rounds the page's real size.
     */
    fun corners(geo: GeoReference, size: Size): List<LatLon> {
        val right = size.widthPx / size.scale.toDouble()
        val bottom = size.heightPx / size.scale.toDouble()
        return listOf(PagePoint(0.0, 0.0), PagePoint(right, 0.0), PagePoint(right, bottom), PagePoint(0.0, bottom))
            .map(geo::toLatLon)
    }
}
