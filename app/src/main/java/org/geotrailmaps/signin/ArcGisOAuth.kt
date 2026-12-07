package org.geotrailmaps.signin

import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64

/**
 * PathCast: the parts of an ArcGIS OAuth 2.0 sign-in (authorization code with PKCE, as a public client) that
 * need no Android, so they can be unit-tested. See docs/decisions/ADR-004-in-app-sign-in-with-oauth-pkce.md.
 * Written from Esri's REST pages and RFC 7636; not yet tried against ArcGIS.
 */
object ArcGisOAuth {
    /** The app's registration. A client id is public; there is no client secret, and none belongs in the app. */
    const val CLIENT_ID = "2P18AiuN0H0lLufF"
    const val REDIRECT_URI = "pathcast://auth"
    const val DEFAULT_PORTAL = "https://www.arcgis.com"

    /** How long the refresh token should last, in minutes: two weeks, ArcGIS's default. */
    const val REFRESH_MINUTES = 20160

    private val random = SecureRandom()

    /** A new code verifier: 43 characters from A-Z a-z 0-9 - _ (RFC 7636 asks for 43 to 128). */
    fun newVerifier(): String = base64Url(ByteArray(32).also(random::nextBytes))

    /** The S256 code challenge for [verifier]. */
    fun challenge(verifier: String): String = base64Url(MessageDigest.getInstance("SHA-256").digest(verifier.toByteArray(Charsets.US_ASCII)))

    /** An unguessable value to carry through the browser and check on the way back. */
    fun newState(): String = base64Url(ByteArray(16).also(random::nextBytes))

    private fun base64Url(bytes: ByteArray) = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes)

    private fun root(portal: String) = portal.trim().trimEnd('/') + "/sharing/rest/oauth2"

    fun authorizeUrl(portal: String, challenge: String, state: String, clientId: String = CLIENT_ID, redirect: String = REDIRECT_URI): String =
        root(portal) + "/authorize?" + form(
            "client_id" to clientId,
            "response_type" to "code",
            "redirect_uri" to redirect,
            "code_challenge" to challenge,
            "code_challenge_method" to "S256",
            "state" to state,
            "expiration" to REFRESH_MINUTES.toString(),
        )

    fun tokenUrl(portal: String) = root(portal) + "/token"

    /** The body of the POST that trades the code for tokens. */
    fun codeRequest(code: String, verifier: String, clientId: String = CLIENT_ID, redirect: String = REDIRECT_URI): String = form(
        "client_id" to clientId,
        "grant_type" to "authorization_code",
        "code" to code,
        "redirect_uri" to redirect,
        "code_verifier" to verifier,
        "f" to "json",
    )

    /** The body of the POST that trades a refresh token for a new access token. */
    fun refreshRequest(refreshToken: String, clientId: String = CLIENT_ID): String = form(
        "client_id" to clientId,
        "grant_type" to "refresh_token",
        "refresh_token" to refreshToken,
        "f" to "json",
    )

    /** The signed-in user's own profile. */
    fun profileUrl(portal: String) = portal.trim().trimEnd('/') + "/sharing/rest/community/self"

    fun profileRequest(accessToken: String): String = form("token" to accessToken, "f" to "json")

    /**
     * The name to credit this user's photos with: first and last name, else the full name, else the username.
     * Null if the answer is an error or names nobody.
     */
    fun profileName(json: Map<String, Any?>): String? {
        if (json["error"] != null) return null
        fun text(key: String) = (json[key] as? String)?.trim().orEmpty()
        return listOf(text("firstName"), text("lastName")).filter { it.isNotEmpty() }.joinToString(" ")
            .ifEmpty { text("fullName") }
            .ifEmpty { text("username") }
            .ifEmpty { null }
    }

    private fun form(vararg pairs: Pair<String, String>) =
        pairs.joinToString("&") { (k, v) -> URLEncoder.encode(k, "UTF-8") + "=" + URLEncoder.encode(v, "UTF-8") }

    /** What came back to the redirect: the code to trade, or why the user did not sign in. */
    sealed class Redirect {
        data class Code(val code: String) : Redirect()
        data class Failed(val message: String) : Redirect()
    }

    /** Reads `pathcast://auth?code=...&state=...` (or `?error=...`). A different state, or a different address, is a failure. */
    fun parseRedirect(uri: String, expectedState: String?, redirect: String = REDIRECT_URI): Redirect {
        val parsed = try { URI(uri) } catch (e: Exception) { return Redirect.Failed("The sign-in answer was not an address.") }
        val want = URI(redirect)
        if (parsed.scheme != want.scheme || parsed.host != want.host) return Redirect.Failed("The sign-in answer came to the wrong address.")
        val query = query(parsed.rawQuery.orEmpty())
        if (expectedState == null || query["state"] != expectedState) return Redirect.Failed("The sign-in answer did not match the request. Try again.")
        query["error"]?.let { return Redirect.Failed(query["error_description"]?.takeIf { d -> d.isNotBlank() } ?: it) }
        val code = query["code"]
        return if (code.isNullOrEmpty()) Redirect.Failed("The sign-in answer had no code.") else Redirect.Code(code)
    }

    private fun query(raw: String): Map<String, String> = raw.split('&').filter { it.isNotEmpty() }.associate {
        val k = it.substringBefore('=')
        val v = it.substringAfter('=', "")
        URLDecoder.decode(k, "UTF-8") to URLDecoder.decode(v, "UTF-8")
    }

    class SignInException(message: String) : Exception(message)

    /** The tokens from a sign-in or a refresh. Times are milliseconds since 1970. */
    data class Tokens(
        val accessToken: String,
        val accessExpiresAt: Long,
        val refreshToken: String?,
        val refreshExpiresAt: Long?,
        val username: String?,
    )

    /**
     * Reads the token endpoint's JSON (as a plain map, so no Android is needed). ArcGIS reports a failure as an
     * "error" object, sometimes with HTTP 200, so the body is checked either way. [now] is when it was received.
     */
    fun parseTokens(json: Map<String, Any?>, now: Long): Tokens {
        (json["error"] as? Map<*, *>)?.let { e ->
            val text = (e["error_description"] ?: e["message"] ?: e["error"] ?: "unknown error").toString()
            throw SignInException(text)
        }
        val access = json["access_token"] as? String ?: throw SignInException("The answer had no access token.")
        val expiresIn = (json["expires_in"] as? Number)?.toLong() ?: throw SignInException("The answer did not say when the token expires.")
        val refreshIn = (json["refresh_token_expires_in"] as? Number)?.toLong()
        return Tokens(
            accessToken = access,
            accessExpiresAt = now + expiresIn * 1000,
            refreshToken = json["refresh_token"] as? String,
            refreshExpiresAt = refreshIn?.let { now + it * 1000 },
            username = json["username"] as? String,
        )
    }

    /** A refresh answers with a new access token and usually no new refresh token or username: keep the old ones. */
    fun afterRefresh(old: Tokens, refreshed: Tokens): Tokens = refreshed.copy(
        refreshToken = refreshed.refreshToken ?: old.refreshToken,
        refreshExpiresAt = if (refreshed.refreshToken != null) refreshed.refreshExpiresAt else old.refreshExpiresAt,
        username = refreshed.username ?: old.username,
    )

    /** True if [accessExpiresAt] is within [marginMs] of [now]: time to refresh before using it. */
    fun needsRefresh(accessExpiresAt: Long, now: Long, marginMs: Long = 5 * 60_000L) = accessExpiresAt - now < marginMs
}
