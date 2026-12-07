package org.geotrailmaps.signin

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * PathCast: the app's ArcGIS sign-in (ADR-004): the system browser in a Custom Tab, PKCE, tokens kept in [TokenVault].
 * Written from Esri's REST pages; not yet tried against ArcGIS. [ArcGisOAuth] holds the parts that need no Android.
 */
class SignIn(private val context: Context) {
    sealed class State {
        object SignedOut : State()
        object Working : State()
        data class SignedIn(val username: String, val portal: String) : State()
        data class Failed(val message: String) : State()
    }

    private val vault = TokenVault(context.applicationContext)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()
    private var current: ArcGisOAuth.Tokens? = null
    private var currentPortal: String = ArcGisOAuth.DEFAULT_PORTAL

    private val _state = MutableStateFlow<State>(
        vault.saved()?.let { State.SignedIn(it.username, it.portal) } ?: State.SignedOut,
    )
    val state: StateFlow<State> = _state

    /** Opens the browser at the ArcGIS sign-in page. The answer arrives in [handleRedirect]. */
    fun start(from: Context, portal: String = ArcGisOAuth.DEFAULT_PORTAL) {
        val verifier = ArcGisOAuth.newVerifier()
        val state = ArcGisOAuth.newState()
        vault.savePending(TokenVault.Pending(verifier, state, portal))
        val url = ArcGisOAuth.authorizeUrl(portal, ArcGisOAuth.challenge(verifier), state)
        _state.value = State.Working
        try {
            val tab = CustomTabsIntent.Builder().build()
            tab.intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            tab.launchUrl(from, Uri.parse(url))
        } catch (e: Exception) {
            vault.takePending()
            _state.value = State.Failed("Couldn't open the browser: ${e.message ?: e.javaClass.simpleName}")
        }
    }

    /** True for an address this class should handle (the redirect after the browser sign-in). */
    fun isRedirect(uri: Uri?) = uri != null && uri.scheme == "pathcast" && uri.host == "auth"

    /** The browser came back with [uri]: check it and trade the code for tokens. */
    fun handleRedirect(uri: Uri) {
        val pending = vault.takePending()
        when (val r = ArcGisOAuth.parseRedirect(uri.toString(), pending?.state)) {
            is ArcGisOAuth.Redirect.Failed -> _state.value = State.Failed(r.message)
            is ArcGisOAuth.Redirect.Code -> {
                _state.value = State.Working
                scope.launch {
                    try {
                        val now = System.currentTimeMillis()
                        val tokens = ArcGisOAuth.parseTokens(post(ArcGisOAuth.tokenUrl(pending!!.portal), ArcGisOAuth.codeRequest(r.code, pending.verifier)), now)
                        val name = tokens.username ?: throw ArcGisOAuth.SignInException("The answer did not name the signed-in user.")
                        lock.withLock {
                            current = tokens
                            currentPortal = pending.portal
                            vault.saveDisplayName(null) // it may be a different account
                            if (tokens.refreshToken != null) vault.save(pending.portal, name, tokens.refreshToken, tokens.refreshExpiresAt)
                        }
                        _state.value = State.SignedIn(name, pending.portal)
                        fetchProfileName()
                    } catch (e: Exception) {
                        _state.value = State.Failed(e.message ?: e.javaClass.simpleName)
                    }
                }
            }
        }
    }

    /**
     * A token for ArcGIS REST calls and the portal it is for, or null if nobody is signed in (or the refresh token
     * has expired or been refused: then the user must sign in again). Refreshes first if it is about to expire.
     * Throws for a network failure, which does not sign the user out.
     */
    suspend fun accessToken(): Pair<String, String>? = lock.withLock {
        withContext(Dispatchers.IO) {
            val now = System.currentTimeMillis()
            val have = current
            if (have != null && !ArcGisOAuth.needsRefresh(have.accessExpiresAt, now)) return@withContext have.accessToken to currentPortal
            val saved = vault.saved() ?: return@withContext null
            if (saved.refreshExpiresAt < now) {
                signOutLocked("Your sign-in has expired. Sign in again.")
                return@withContext null
            }
            try {
                val answer = ArcGisOAuth.parseTokens(post(ArcGisOAuth.tokenUrl(saved.portal), ArcGisOAuth.refreshRequest(saved.refreshToken)), now)
                val old = have ?: ArcGisOAuth.Tokens("", 0, saved.refreshToken, saved.refreshExpiresAt, saved.username)
                val merged = ArcGisOAuth.afterRefresh(old, answer)
                current = merged
                currentPortal = saved.portal
                if (merged.refreshToken != null && merged.refreshToken != saved.refreshToken) {
                    vault.save(saved.portal, saved.username, merged.refreshToken, merged.refreshExpiresAt)
                }
                merged.accessToken to saved.portal
            } catch (e: ArcGisOAuth.SignInException) {
                // ArcGIS refused the refresh token (revoked or expired): sign in again.
                signOutLocked("Your sign-in was refused. Sign in again: ${e.message}")
                null
            }
        }
    }

    /** The name for crediting camera photos, or null when signed out or not yet fetched. */
    fun profileName(): String? = if (_state.value is State.SignedIn) vault.displayName() else null

    /** Fetches the profile's name if signed in and it isn't stored yet. Quiet on failure: it is tried again later. */
    fun fetchProfileName() {
        scope.launch {
            if (vault.saved() == null || vault.displayName() != null) return@launch
            runCatching {
                val (token, portal) = accessToken() ?: return@launch
                ArcGisOAuth.profileName(post(ArcGisOAuth.profileUrl(portal), ArcGisOAuth.profileRequest(token)))?.let(vault::saveDisplayName)
            }
        }
    }

    /** Forgets the tokens in this app. The token is not revoked at ArcGIS (ADR-004). */
    fun signOut() {
        scope.launch { lock.withLock { signOutLocked(null) } }
    }

    private fun signOutLocked(why: String?) {
        current = null
        vault.clear()
        _state.value = if (why == null) State.SignedOut else State.Failed(why)
    }

    private fun post(url: String, body: String): Map<String, Any?> {
        val conn = URL(url).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "POST"
            conn.connectTimeout = 15_000
            conn.readTimeout = 30_000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val stream = if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            return try { toMap(JSONObject(text)) } catch (e: Exception) {
                throw ArcGisOAuth.SignInException("ArcGIS answered with something unexpected (HTTP ${conn.responseCode}).")
            }
        } finally {
            conn.disconnect()
        }
    }

    private fun toMap(o: JSONObject): Map<String, Any?> = o.keys().asSequence().associateWith { k ->
        when (val v = o.get(k)) {
            is JSONObject -> toMap(v)
            JSONObject.NULL -> null
            else -> v
        }
    }
}
