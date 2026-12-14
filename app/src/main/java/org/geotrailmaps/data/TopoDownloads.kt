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
 * Searches a [TopoSource] and downloads quads with Android's DownloadManager, so a large file carries on with the
 * app in the background, then imports each into the library. A download that finishes while the app isn't
 * running is imported the next time [watch] is called.
 */
class TopoDownloads(private val context: Context, private val library: MapLibrary) {
    private companion object {
        const val USER_AGENT = "GeoTrailMaps (Android geospatial PDF viewer)"
    }

    private val manager = context.getSystemService(DownloadManager::class.java)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var watcher: Job? = null

    private val _progress = MutableStateFlow(mapOf<String, Float?>())
    /** By map name: how much of each download has arrived (0..1), or null while that isn't known or it is importing. */
    val progress: StateFlow<Map<String, Float?>> = _progress

    /** The quads around [at]; throws if the source can't be reached or its answer can't be read. */
    suspend fun search(source: TopoSource, at: LatLon): List<TopoQuad> = withContext(Dispatchers.IO) {
        val conn = open(source.queryUrl(at))
        try {
            check(conn.responseCode == 200) { "The search answered ${conn.responseCode}" }
            source.pick(plain(JSONObject(conn.inputStream.bufferedReader().use { it.readText() })), at)
        } finally {
            conn.disconnect()
        }
    }

    private fun open(url: String) = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 15_000
        readTimeout = 45_000
        setRequestProperty("User-Agent", USER_AGENT)
    }

    private fun plain(o: JSONObject): Map<String, Any?> = o.keys().asSequence().associateWith { value(o.get(it)) }

    private fun value(v: Any): Any? = when (v) {
        is JSONObject -> plain(v)
        is JSONArray -> List(v.length()) { value(v.get(it)) }
        JSONObject.NULL -> null
        else -> v
    }

    /**
     * The address the file is really at, and its size (0 if not said). Redirects are followed here because the
     * Forest Service's has unencoded spaces, and so a missing map is caught before a download starts.
     */
    private fun locate(url: String): Pair<String, Long> {
        var at = url
        repeat(5) {
            val conn = open(at)
            try {
                conn.requestMethod = "HEAD"
                conn.instanceFollowRedirects = false
                val code = conn.responseCode
                if (code == 200 && conn.contentType?.contains("pdf", ignoreCase = true) == true) {
                    return at to conn.contentLengthLong.coerceAtLeast(0)
                }
                val next = conn.getHeaderField("Location")
                if (code !in 300..399 || next == null) throw ImportException("That map isn't available to download.")
                at = URL(URL(at), next.replace(" ", "%20")).toString()
                if (!at.startsWith("https://")) throw ImportException("That map isn't available to download.")
            } finally {
                conn.disconnect()
            }
        }
        throw ImportException("That map isn't available to download.")
    }

    /** Names asked for and not yet handed to DownloadManager. Main thread only. */
    private val starting = mutableSetOf<String>()

    /** Starts downloading [quad]; says so if it can't. */
    fun download(quad: TopoQuad) {
        if (quad.mapName in _progress.value) return
        starting += quad.mapName
        _progress.value += quad.mapName to null
        scope.launch {
            val problem = try {
                val (url, size) = withContext(Dispatchers.IO) { locate(quad.url) }
                // Cancelled while the address was being looked up.
                if (quad.mapName !in starting) return@launch
                // The download, the library's copy and the rendered thumbnail are all on the phone at once.
                if (context.filesDir.usableSpace < maxOf(size, quad.bytes) * 3) {
                    "Not enough free space for this map."
                } else {
                    manager.enqueue(
                        DownloadManager.Request(Uri.parse(url))
                            .setTitle(quad.mapName)
                            .addRequestHeader("User-Agent", USER_AGENT)
                            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
                            .setDestinationInExternalFilesDir(context, "topo", "${quad.mapName}.pdf"),
                    )
                    null
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                (e as? ImportException)?.message ?: "Couldn't start the download."
            }
            starting -= quad.mapName
            if (problem != null) {
                _progress.value -= quad.mapName
                say(problem)
            } else {
                watch()
            }
        }
    }

    /** Stops the download of [name] and deletes what arrived. */
    fun cancel(name: String) {
        starting -= name
        downloads().filter { it.name == name }.forEach { manager.remove(it.id) }
        _progress.value -= name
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
                _progress.value = starting.associateWith { null } + all.associate { d ->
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
            _progress.value = starting.associateWith { null }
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
