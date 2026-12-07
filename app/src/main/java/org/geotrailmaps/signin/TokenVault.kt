package org.geotrailmaps.signin

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * PathCast: what the app keeps between runs of the ArcGIS sign-in (ADR-004). The refresh token is encrypted with a
 * key held in the Android Keystore (AES-GCM); the rest is not secret. All of it is in the app's private storage.
 * A sign-in in progress (the PKCE verifier and state) is kept here too, since the system may stop the app while the
 * browser is in front.
 */
class TokenVault(context: Context) {
    private val prefs = context.getSharedPreferences("arcgis_signin", Context.MODE_PRIVATE)

    class Saved(val portal: String, val username: String, val refreshToken: String, val refreshExpiresAt: Long)

    fun saved(): Saved? {
        val portal = prefs.getString("portal", null) ?: return null
        val username = prefs.getString("username", null) ?: return null
        val sealed = prefs.getString("refresh", null) ?: return null
        val token = runCatching { open(sealed) }.getOrNull() ?: return null
        return Saved(portal, username, token, prefs.getLong("refreshExpiresAt", Long.MAX_VALUE))
    }

    fun save(portal: String, username: String, refreshToken: String, refreshExpiresAt: Long?) = prefs.edit {
        putString("portal", portal)
        putString("username", username)
        putString("refresh", seal(refreshToken))
        putLong("refreshExpiresAt", refreshExpiresAt ?: Long.MAX_VALUE)
    }

    /** The signed-in user's name from their profile, once fetched. */
    fun displayName(): String? = prefs.getString("displayName", null)

    fun saveDisplayName(name: String?) = prefs.edit { if (name == null) remove("displayName") else putString("displayName", name) }

    fun clear() = prefs.edit { clear() }

    class Pending(val verifier: String, val state: String, val portal: String)

    fun savePending(p: Pending) = prefs.edit {
        putString("pendingVerifier", p.verifier)
        putString("pendingState", p.state)
        putString("pendingPortal", p.portal)
    }

    /** The sign-in that was started, once: reading it removes it, so a code can't be used twice. */
    fun takePending(): Pending? {
        val v = prefs.getString("pendingVerifier", null)
        val s = prefs.getString("pendingState", null)
        val p = prefs.getString("pendingPortal", null)
        prefs.edit { remove("pendingVerifier"); remove("pendingState"); remove("pendingPortal") }
        return if (v != null && s != null && p != null) Pending(v, s, p) else null
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(
                KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build(),
            )
            generateKey()
        }
    }

    private fun seal(text: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val out = cipher.doFinal(text.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(cipher.iv, Base64.NO_WRAP) + ":" + Base64.encodeToString(out, Base64.NO_WRAP)
    }

    private fun open(sealed: String): String {
        val (iv, data) = sealed.split(':', limit = 2)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)))
        }
        return String(cipher.doFinal(Base64.decode(data, Base64.NO_WRAP)), Charsets.UTF_8)
    }

    private companion object {
        const val ALIAS = "pathcast_arcgis_refresh"
    }
}
