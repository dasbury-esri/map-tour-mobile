package org.geotrailmaps.publish

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.geotrailmaps.signin.SignIn
import org.geotrailmaps.ui.saveTripToDownloads
import org.json.JSONObject
import java.io.File

/**
 * PathCast: publishes a trip zip to ArcGIS from inside the app (docs/decisions/ADR-004). The publisher is the
 * project's Python code, run by Chaquopy; the access token comes from [SignIn]. Runs in the app's own scope, and
 * [PublishService] keeps the app running meanwhile, so the user can switch apps or lock the phone.
 * Seen working on a phone 2026-12-07 (build .21: four places with photos and a map picture, under 10 seconds).
 */
class InAppPublish(private val context: Context, private val signIn: SignIn) {
    class Item(val type: String, val id: String, val title: String)

    companion object {
        /** The publisher's --smooth-track value when smoothing is on: meant like ArcGIS Pro's PAEK tolerance. */
        const val SMOOTH_METRES = 30
    }

    sealed class State {
        object Idle : State()
        data class Running(val log: String, val cancelling: Boolean = false) : State()
        /** [builderUrl] is the draft story's editor, or the web map's item page if only a web map was made. */
        data class Done(val builderUrl: String?, val items: List<Item>, val log: String) : State()
        /** [items] were created before the failure and stay in ArcGIS until the owner deletes them. */
        data class Failed(val message: String, val items: List<Item>, val log: String, val cancelled: Boolean = false) : State()
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow<State>(State.Idle)
    val state: StateFlow<State> = _state

    fun isRunning() = _state.value is State.Running

    /** Closes the result. A run in progress is not stopped. */
    fun dismiss() {
        if (isRunning()) return
        _state.value = State.Idle
        context.getSystemService(NotificationManager::class.java).cancel(PublishService.RESULT_ID)
    }

    /** True between [prepare] and [start] or [abort]. Used from the main thread only. */
    private var preparing = false

    /** Counts [prepare] calls, so an export that was cancelled can't take over a later publish. */
    private var run = 0

    @Volatile
    private var cancelRequested = false

    /** The trip file of the latest publish, and whether Downloads already has a copy: for "Save a copy" after a failure. */
    private var zipFile: File? = null
    private var zipSaved = false

    fun canSaveCopy() = !zipSaved && zipFile?.isFile == true

    /** The name the copy was saved under, or null if it couldn't be. */
    suspend fun saveCopy(): String? = zipFile?.let { saveTripToDownloads(context, it) }?.also { zipSaved = true }

    /**
     * For a publish that must first write the trip: call while the user's tap is still on screen, so that
     * [PublishService] can start (Android refuses it from the background). [start] or [abort] must follow.
     */
    fun prepare(): Int? {
        if (isRunning()) return null
        preparing = true
        run++
        begin("Preparing the tour…")
        return run
    }

    /**
     * Stops the publish. While the trip is still being prepared nothing has been sent; once it is being sent, the
     * request in progress finishes, no further one is made, and what was already created is listed (not deleted).
     */
    fun cancel() {
        if (!isRunning()) return
        cancelRequested = true
        if (preparing) {
            preparing = false
            _state.value = cancelled(emptyList(), "")
            return
        }
        _state.value = State.Running((_state.value as? State.Running)?.log.orEmpty(), cancelling = true)
        scope.launch(Dispatchers.IO) {
            runCatching { if (Python.isStarted()) Python.getInstance().getModule("pathcast_publish").callAttr("cancel") }
        }
    }

    private fun cancelled(items: List<Item>, log: String) =
        State.Failed(if (items.isEmpty()) "Nothing was created in your ArcGIS account." else "Publishing stopped part way.", items, log, cancelled = true)

    /** The trip could not be written after [prepare]. Does nothing otherwise. */
    fun abort(ticket: Int?, message: String) {
        if (!preparing || ticket != run) return
        preparing = false
        _state.value = State.Failed(message, emptyList(), "")
    }

    private fun begin(line: String) {
        cancelRequested = false
        zipFile = null
        _state.value = State.Running(line)
        context.getSystemService(NotificationManager::class.java).cancel(PublishService.RESULT_ID)
        // Android refuses to start the service if the app is already in the background; publish anyway, unprotected.
        runCatching { context.startForegroundService(Intent(context, PublishService::class.java)) }
    }

    /** [smooth] draws the track smoothed in the web map; the trip bundle and its places keep the GPS positions. */
    fun start(zip: File, smooth: Boolean = true, ticket: Int? = null, alreadySaved: Boolean = false) {
        if (ticket != null) {
            // Prepared earlier: drop it if it was cancelled meanwhile.
            if (!preparing || ticket != run) return
            preparing = false
            _state.value = State.Running("Signing in…")
        } else {
            if (isRunning()) return
            begin("Signing in…")
        }
        zipFile = zip
        zipSaved = alreadySaved
        scope.launch { publish(zip, smooth) }
    }

    private suspend fun publish(zip: File, smooth: Boolean) {
        val root = File(context.cacheDir, "publish")
        try {
            val signed = try {
                signIn.accessToken()
            } catch (e: java.io.IOException) {
                _state.value = State.Failed("Couldn't reach ArcGIS to check your sign-in: ${e.message ?: e.javaClass.simpleName}", emptyList(), "")
                return
            }
            if (signed == null) {
                _state.value = State.Failed("You're not signed in. Open Settings → ArcGIS → Sign in, then publish again.", emptyList(), "")
                return
            }
            val (token, portal) = signed
            if (cancelRequested) {
                _state.value = cancelled(emptyList(), "")
                return
            }
            root.deleteRecursively()
            // Builds .20 and .21 left each published trip unpacked here; clear them once.
            File(context.cacheDir, "chaquopy/tmp").listFiles { f -> f.name.startsWith("trip-bundle-") }?.forEach { it.deleteRecursively() }
            val out = File(root, "run-${System.currentTimeMillis()}")
            if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
            val module = Python.getInstance().getModule("pathcast_publish")
            module.callAttr("reset")
            // A cancel before this line is seen here; one after it reaches the publisher's flag.
            if (cancelRequested) {
                _state.value = cancelled(emptyList(), "")
                return
            }
            _state.value = State.Running("Starting…")
            val poller = scope.launch(Dispatchers.IO) {
                while (isActive) {
                    delay(400)
                    val log = runCatching { module.callAttr("progress").toString() }.getOrNull() ?: continue
                    if (log.isNotEmpty() && _state.value is State.Running) _state.value = State.Running(log, cancelling = cancelRequested)
                }
            }
            val answer = try {
                withContext(Dispatchers.IO) { module.callAttr("publish", zip.path, out.path, token, portal, if (smooth) SMOOTH_METRES else 0).toString() }
            } finally {
                poller.cancel()
            }
            val log = module.callAttr("progress").toString()
            val json = JSONObject(answer)
            val items = json.optJSONObject("published")?.optJSONArray("items")?.let { a ->
                (0 until a.length()).map { i -> a.getJSONObject(i).let { Item(it.optString("type"), it.optString("id"), it.optString("title")) } }
            }.orEmpty()
            _state.value = if (json.optInt("rc", 1) == 0) {
                State.Done(builderUrl(portal, items), items, log)
            } else if (json.optBoolean("cancelled")) {
                cancelled(items, log)
            } else {
                State.Failed(json.optString("error").takeIf { it.isNotBlank() && it != "null" }?.removePrefix("error: ") ?: "The publisher stopped without saying why.", items, log)
            }
        } catch (e: Exception) {
            _state.value = State.Failed("${e.javaClass.simpleName}: ${e.message ?: "no message"}", emptyList(), "")
        } finally {
            root.deleteRecursively()
        }
    }

    private fun builderUrl(portal: String, items: List<Item>): String? {
        items.firstOrNull { it.type == "StoryMap" }?.let {
            // The story builder lives at storymaps.arcgis.com for ArcGIS Online; a portal's own address is not known here.
            return if (portal.trimEnd('/') == "https://www.arcgis.com") "https://storymaps.arcgis.com/stories/${it.id}/edit" else "${portal.trimEnd('/')}/home/item.html?id=${it.id}"
        }
        return items.firstOrNull()?.let { "${portal.trimEnd('/')}/home/item.html?id=${it.id}" }
    }
}
