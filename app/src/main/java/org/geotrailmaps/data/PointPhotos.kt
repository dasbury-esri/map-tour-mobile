package org.geotrailmaps.data

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.provider.MediaStore
import androidx.core.content.FileProvider
import java.io.File
import java.io.IOException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

// PathCast: photos on points. Kept in its own file, apart from upstream's, so upstream merges stay easy.

/**
 * A photo on a point. The file lives in the app's photos folder ([PhotoStore]), one folder for
 * every map, so a point keeps its photos whichever map or layer it ends up in.
 */
data class PointPhoto(
    /** File name in the photos folder, e.g. "3f2c…e1.jpg"; never a path. */
    val file: String,
    /** Credit, plain text, e.g. "photo: Jane Doe". */
    val attribution: String = "",
    /** Description for screen readers; empty means not written yet. */
    val alt: String = "",
) {
    companion object {
        /** A guided Map Tour in ArcGIS StoryMaps shows at most this many photos per place. */
        const val MAX_PER_POINT = 5

        /** A stored file name, as [PhotoStore] makes them: no folders, no "..". */
        fun isSafeName(name: String) = name.isNotEmpty() && name.none { it == '/' || it == '\\' } && name != "." && name != ".."
    }
}

object PhotoStore {
    private const val DIR = "photos"

    fun dir(context: Context) = File(context.filesDir, DIR).apply { mkdirs() }

    fun file(context: Context, name: String): File? = if (PointPhoto.isSafeName(name)) File(dir(context), name) else null

    /** A new, empty file for the camera to write into. */
    fun newCameraFile(context: Context) = File(dir(context), "${UUID.randomUUID()}.jpg")

    /** A content URI the camera app can write [file] through (see res/xml/file_paths.xml). */
    fun uriFor(context: Context, file: File): Uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)

    /**
     * Copies a picked image into the store and returns its file name; null if it isn't a JPEG or
     * PNG (what the publisher and StoryMaps take) or couldn't be copied. Copied byte for byte, so
     * its EXIF (time taken, orientation) stays.
     */
    fun import(context: Context, uri: Uri): String? {
        val ext = when (context.contentResolver.getType(uri)) {
            "image/jpeg" -> "jpg"
            "image/png" -> "png"
            else -> return null
        }
        val out = File(dir(context), "${UUID.randomUUID()}.$ext")
        return try {
            context.contentResolver.openInputStream(uri)?.use { input -> out.outputStream().use { input.copyTo(it) } } ?: return null
            out.name
        } catch (e: Exception) {
            out.delete()
            null
        }
    }

    /**
     * Saves a copy of a photo taken with "Take photo" to the phone's gallery (Pictures/PathCast),
     * byte for byte so its EXIF stays, so it isn't only inside the app. No permission is needed
     * to add the app's own pictures. False if it couldn't be saved; the app's copy is kept either way.
     */
    fun saveToGallery(context: Context, file: File): Boolean {
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, "PathCast_" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date(file.lastModified())) + ".jpg")
            put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
            put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/PathCast")
            put(MediaStore.Images.Media.IS_PENDING, 1)
        }
        val uri = try {
            resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
        } catch (e: Exception) {
            null
        } ?: return false
        return try {
            resolver.openOutputStream(uri)?.use { out -> file.inputStream().use { it.copyTo(out) } } ?: throw IOException("No output stream")
            if (resolver.update(uri, ContentValues().apply { put(MediaStore.Images.Media.IS_PENDING, 0) }, null, null) != 1) throw IOException("Not published")
            true
        } catch (e: Exception) {
            runCatching { resolver.delete(uri, null, null) }
            false
        }
    }

    /** A small upright bitmap of [file] for the sheet, or null if it can't be read. */
    fun thumbnail(file: File, sizePx: Int): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null
        var sample = 1
        while (bounds.outWidth / (sample * 2) >= sizePx && bounds.outHeight / (sample * 2) >= sizePx) sample *= 2
        val bitmap = BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample }) ?: return null
        val degrees = runCatching {
            when (ExifInterface(file.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
                ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                else -> 0f
            }
        }.getOrDefault(0f)
        if (degrees == 0f) return bitmap
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, Matrix().apply { postRotate(degrees) }, true)
    }

    private fun prefs(context: Context) = context.getSharedPreferences("pathcast", Context.MODE_PRIVATE)

    /** The credit last typed, given to new photos. */
    fun lastCredit(context: Context): String = prefs(context).getString("photoCredit", "") ?: ""

    fun setLastCredit(context: Context, credit: String) = prefs(context).edit().putString("photoCredit", credit).apply()

    /** Whether camera photos are credited with the signed-in ArcGIS user's name (Settings → ArcGIS). */
    fun creditsProfileName(context: Context): Boolean = prefs(context).getBoolean("creditProfileName", true)

    fun setCreditsProfileName(context: Context, on: Boolean) = prefs(context).edit().putBoolean("creditProfileName", on).apply()

    /** Whether "Take photo" opens Open Camera rather than the phone's camera (Settings → Camera). */
    fun usesOpenCamera(context: Context): Boolean = prefs(context).getBoolean("openCamera", false)

    fun setUsesOpenCamera(context: Context, on: Boolean) = prefs(context).edit().putBoolean("openCamera", on).apply()
}
