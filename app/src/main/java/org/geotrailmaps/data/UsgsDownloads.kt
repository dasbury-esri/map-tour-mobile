package org.geotrailmaps.data

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.widget.Toast
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.geotrailmaps.geo.LatLon
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/**
 * PathCast: searches USGS and downloads quads with Android's DownloadManager, so a large file carries on with the
 * app in the background, then imports each into the library. A download that finishes while the app isn't
 * running is imported the next time [watch] is called.
 */
class UsgsDownloads(private val context: Context, private val library: MapLibrary) {
    private companion object {
        const val USER_AGENT = "PathCast (Android field map app)"
    }

    private val manager = context.getSystemService(DownloadManager::class.java)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var watcher: Job? = null

    private val _progress = MutableStateFlow(mapOf<String, Float?>())
    /** By map name: how much of each download has arrived (0..1), or null while that isn't known or it is importing. */
    val progress: StateFlow<Map<String, Float?>> = _progress

    /** The quads around [at]; throws if USGS can't be reached or its answer can't be read. */
    suspend fun search(at: LatLon): List<UsgsQuad> = withContext(Dispatchers.IO) {
        val conn = URL(UsgsTopo.queryUrl(at)).openConnection() as HttpURLConnection
        try {
            conn.connectTimeout = 15_000
            conn.readTimeout = 45_000
            conn.setRequestProperty("User-Agent", USER_AGENT)
            check(conn.responseCode == 200) { "USGS answered ${conn.responseCode}" }
            val items = JSONObject(conn.inputStream.bufferedReader().use { it.readText() }).getJSONArray("items")
            UsgsTopo.pick(List(items.length()) { plain(items.getJSONObject(it)) }, at)
        } finally {
            conn.disconnect()
        }
    }

    private fun plain(o: JSONObject): Map<String, Any?> = o.keys().asSequence().associateWith { key ->
        when (val v = o.get(key)) {
            is JSONObject -> plain(v)
            is JSONArray, JSONObject.NULL -> null
            else -> v
        }
    }

    /** Starts downloading [quad]; a message if it can't start. */
    fun download(quad: UsgsQuad): String? {
        if (quad.mapName in _progress.value) return null
        // The download, the library's copy and the rendered thumbnail are all on the phone at once.
        if (context.filesDir.usableSpace < quad.bytes * 3) return "Not enough free space for this map."
        return try {
            manager.enqueue(
                DownloadManager.Request(Uri.parse(quad.url))
                    .setTitle(quad.mapName)
                    .addRequestHeader("User-Agent", USER_AGENT)
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
                    .setDestinationInExternalFilesDir(context, "usgs", "${quad.mapName}.pdf"),
            )
            _progress.value += quad.mapName to null
            watch()
            null
        } catch (e: Exception) {
            "Couldn't start the download."
        }
    }

    private class Download(val id: Long, val name: String, val status: Int, val done: Long, val total: Long, val file: String?)

    private fun downloads(): List<Download> = manager.query(DownloadManager.Query())?.use { c ->
        fun column(name: String) = c.getColumnIndexOrThrow(name)
        buildList {
            while (c.moveToNext()) add(
                Download(
                    c.getLong(column(DownloadManager.COLUMN_ID)),
                    c.getString(column(DownloadManager.COLUMN_TITLE)).orEmpty(),
                    c.getInt(column(DownloadManager.COLUMN_STATUS)),
                    c.getLong(column(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)),
                    c.getLong(column(DownloadManager.COLUMN_TOTAL_SIZE_BYTES)),
                    c.getString(column(DownloadManager.COLUMN_LOCAL_URI)),
                ),
            )
        }
    }.orEmpty()

    /** Stops the download of [name] and deletes what arrived. */
    fun cancel(name: String) {
        downloads().filter { it.name == name }.forEach { manager.remove(it.id) }
        _progress.value -= name
    }

    /** Follows the downloads until none are left, importing each as it arrives. Safe to call again. */
    fun watch() {
        if (watcher?.isActive == true) return
        watcher = scope.launch {
            while (true) {
                // Small, and on the main thread so nothing can be queued between an empty answer and the loop ending.
                val all = downloads()
                if (all.isEmpty()) break
                _progress.value = all.associate { d ->
                    d.name to if (d.total > 0 && d.status != DownloadManager.STATUS_SUCCESSFUL) d.done.toFloat() / d.total else null
                }
                for (d in all) when (d.status) {
                    DownloadManager.STATUS_SUCCESSFUL -> finish(d)
                    DownloadManager.STATUS_FAILED -> {
                        manager.remove(d.id)
                        say("Couldn't download ${d.name}.")
                    }
                }
                delay(1000)
            }
            _progress.value = emptyMap()
        }
    }

    private suspend fun finish(d: Download) {
        try {
            val path = d.file?.let { Uri.parse(it).path } ?: throw ImportException("Couldn't find the downloaded ${d.name}.")
            library.import(Uri.fromFile(File(path)))
            say("Added ${d.name} to My Maps.")
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            say((e as? ImportException)?.message ?: "Couldn't import ${d.name}.")
        } finally {
            manager.remove(d.id) // the downloaded file too: the library has its own copy
        }
    }

    private fun say(text: String) = Toast.makeText(context, text, Toast.LENGTH_LONG).show()
}
