package com.openvibes.tradeloft.data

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

/** What the phone remembers. The session token is encrypted with a key that never leaves the Android Keystore. */
class Store(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("tradeloft", Context.MODE_PRIVATE)

    val server: String get() = prefs.getString("server", "").orEmpty()
    val email: String get() = prefs.getString("email", "").orEmpty()
    private val token: String? get() = prefs.getString("token", null)?.let(::decrypt)

    /** The foreground service that asks every 15 seconds. */
    var live: Boolean
        get() = prefs.getBoolean("live", false)
        set(value) = prefs.edit { putBoolean("live", value) }

    var span: String
        get() = prefs.getString("span", "1Y").orEmpty()
        set(value) = prefs.edit { putString("span", value) }

    var sort: String
        get() = prefs.getString("sort", "move").orEmpty()
        set(value) = prefs.edit { putString("sort", value) }

    /** The list last looked at; 0 is the first one. */
    var list: Int
        get() = prefs.getInt("list", 0)
        set(value) = prefs.edit { putInt("list", value) }

    /** loft, white, black, or device: whatever the phone uses at the moment. */
    var theme: String
        get() = prefs.getString("theme", "loft").orEmpty()
        set(value) = prefs.edit { putString("theme", value) }

    /** Only the figures. */
    var simple: Boolean
        get() = prefs.getBoolean("simple", false)
        set(value) = prefs.edit { putBoolean("simple", value) }

    /** How the portfolio is sorted, and how far back its line goes. */
    var ownSort: String
        get() = prefs.getString("own_sort", "size").orEmpty()
        set(value) = prefs.edit { putString("own_sort", value) }

    /** all, stocks or crypto. */
    var ownPart: String
        get() = prefs.getString("own_part", "all").orEmpty()
        set(value) = prefs.edit { putString("own_part", value) }

    /** What the last coin was paid with. */
    var coinCurrency: String
        get() = prefs.getString("coin_currency", "INR").orEmpty()
        set(value) = prefs.edit { putString("coin_currency", value) }

    var ownSpan: String
        get() = prefs.getString("own_span", "All").orEmpty()
        set(value) = prefs.edit { putString("own_span", value) }

    /** What a person would put into one trade. */
    var capital: Int
        get() = prefs.getInt("capital", 100_000)
        set(value) = prefs.edit { putInt("capital", value) }

    var askedNotifications: Boolean
        get() = prefs.getBoolean("asked_notifications", false)
        set(value) = prefs.edit { putBoolean("asked_notifications", value) }

    fun api(cache: Cache): Api? {
        val address = server
        val secret = token
        return if (address.isNotBlank() && !secret.isNullOrBlank()) Api(address, secret, cache) else null
    }

    fun saveSession(base: String, session: Session) = prefs.edit(commit = true) {
        putString("server", base)
        putString("token", encrypt(session.token))
        putString("email", session.user.email)
    }

    /** Keeps the server and the email, so signing in again is one field. */
    fun clearSession() = prefs.edit(commit = true) {
        remove("token")
        remove("live")
        remove("list")
    }

    private fun secretKey(): SecretKey {
        val keys = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (keys.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val make = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        make.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return make.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        return Base64.encodeToString(cipher.iv + cipher.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    }

    private fun decrypt(stored: String): String? = runCatching {
        val raw = Base64.decode(stored, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(128, raw, 0, 12))
        String(cipher.doFinal(raw, 12, raw.size - 12))
    }.getOrNull()

    private companion object {
        const val ALIAS = "tradeloft-session"
        const val TRANSFORM = "AES/GCM/NoPadding"
    }
}
