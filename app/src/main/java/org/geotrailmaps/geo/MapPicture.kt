package org.geotrailmaps.geo

import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * PathCast: the field map as a picture for a trip bundle (manifest map.image), because an ArcGIS
 * web map's media layer takes only a JPEG or PNG. This is the plain arithmetic; rendering lives in
 * ui/MapPictureExport.kt.
 *
 * The picture shows a [Region] of the first page: the part around the trip, not the whole page, so a
 * walk on a large map gets the pixels instead of the margins. Its four corners are placed on the
 * earth with the map's own [GeoReference].
 */
object MapPicture {
    /**
     * The most the isolated PDF worker will draw (render/PdfRenderService.kt rejects more than
     * 4096 a side or 8,000,000 pixels). Kept just under, and not raised: that limit is a safety boundary.
     */
    const val MAX_SIDE = 4096
    const val MAX_PIXELS = 7_900_000L

    /** Sharper than 288 dpi adds nothing for a picture that is viewed on a web map. */
    const val MAX_SCALE = 4f

    /**
     * The smallest region drawn, in PDF points a side (800 points is 11 inches of paper; about 6.8 km of a 1:24,000
     * map): some of the map around a short walk. Was 400, which the owner found too tight (2026-12-06).
     */
    const val MIN_SIDE = 800.0

    /** How many times the trip's own size the region is: the trip fills the middle quarter of its width and height. Was 2. */
    const val SPREAD = 4.0

    /** Which part of the page the picture shows. */
    enum class Area {
        /** The area around the trip: sharper, but only that. */
        AROUND_TRIP,

        /** The whole page: all of the map, softer. */
        WHOLE_MAP,
    }

    /** A rectangle of the page in PDF points, origin at the page's top-left, y down (as [PagePoint]). */
    data class Region(val left: Double, val top: Double, val right: Double, val bottom: Double) {
        val width get() = right - left
        val height get() = bottom - top
    }

    data class Size(val scale: Float, val widthPx: Int, val heightPx: Int)

    /**
     * The part of the page to draw for a trip whose points are [points]: their bounding box [SPREAD] times
     * as wide and high (one and a half times its size added on each side), at least [MIN_SIDE] each way, and
     * kept inside the page. The whole page if there are no points, or if [area] is [Area.WHOLE_MAP].
     */
    fun region(geo: GeoReference, pageWidth: Int, pageHeight: Int, points: List<LatLon>, area: Area = Area.AROUND_TRIP): Region {
        val page = Region(0.0, 0.0, pageWidth.toDouble(), pageHeight.toDouble())
        if (points.isEmpty() || area == Area.WHOLE_MAP) return page
        val pages = points.map(geo::toPage)
        val xs = fit((pages.minOf { it.x } + pages.maxOf { it.x }) / 2, max((pages.maxOf { it.x } - pages.minOf { it.x }) * SPREAD, MIN_SIDE), page.width)
        val ys = fit((pages.minOf { it.y } + pages.maxOf { it.y }) / 2, max((pages.maxOf { it.y } - pages.minOf { it.y }) * SPREAD, MIN_SIDE), page.height)
        return Region(xs.first, ys.first, xs.second, ys.second)
    }

    /** [size] centred on [centre], moved to stay inside 0..[limit], or all of it if it doesn't fit. */
    private fun fit(centre: Double, size: Double, limit: Double): Pair<Double, Double> {
        if (size >= limit) return 0.0 to limit
        val a = (centre - size / 2).coerceIn(0.0, limit - size)
        return a to a + size
    }

    /** The picture size for [region], within the worker's limits. */
    fun size(region: Region): Size {
        require(region.width > 0 && region.height > 0) { "Empty region" }
        val scale = minOf(
            MAX_SCALE,
            MAX_SIDE.toFloat() / region.width.toFloat(),
            MAX_SIDE.toFloat() / region.height.toFloat(),
            sqrt(MAX_PIXELS.toDouble() / (region.width * region.height)).toFloat(),
        ) * 0.999f
        return Size(
            scale,
            floor(region.width * scale).toInt().coerceAtLeast(1),
            floor(region.height * scale).toInt().coerceAtLeast(1),
        )
    }

    /**
     * Where the picture's corners are, in the order upper-left, upper-right, lower-right,
     * lower-left. Taken from what was drawn (pixels / scale from the region's corner), not the
     * region's nominal size, which the whole pixels round.
     */
    fun corners(geo: GeoReference, region: Region, size: Size): List<LatLon> {
        val right = region.left + size.widthPx / size.scale.toDouble()
        val bottom = region.top + size.heightPx / size.scale.toDouble()
        return listOf(PagePoint(region.left, region.top), PagePoint(right, region.top), PagePoint(right, bottom), PagePoint(region.left, bottom))
            .map(geo::toLatLon)
    }
}
