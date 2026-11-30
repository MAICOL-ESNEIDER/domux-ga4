package com.dracknoval.domux.data

import android.content.Context
import android.util.Base64
import android.util.Log
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONObject
import java.security.GeneralSecurityException
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties

object Session {
    var token: String? = null
    var userId: Int? = null
    var userName: String? = null
    var lastName: String? = null
    var email: String? = null
    var role: String? = null
    var apartment: String? = null
    var isMinor: Boolean = false
    var parentalConsent: Boolean = false

    // Sube cada vez que cambian los datos de la sesión (por ejemplo, al cambiar de guardia con su
    // PIN): quien dibuja algo con ellos, como el menú lateral, lo lee para volver a dibujarse.
    var changeCount by mutableIntStateOf(0)
        private set

    // Verdadero cuando el administrador le restableció la contraseña: la app muestra la pantalla
    // para poner una propia y no deja hacer nada más hasta que la cambie.
    var mustChangePassword by mutableStateOf(false)
        private set

    // Verdadero mientras la persona no haya aceptado los textos legales vigentes: la app muestra la
    // pantalla «Acepto» y no deja hacer nada más hasta que acepte (después de cambiar la contraseña, si toca).
    var legalAcceptanceRequired by mutableStateOf(false)

    val isAdmin: Boolean get() = role == "ADMIN"
    val isResident: Boolean get() = role == "RESIDENT"
    val isGuard: Boolean get() = role == "GUARD"

    fun bearer(): String = token?.let { "Bearer ".plus(it) } ?: ""

    fun persist(context: Context) {
        val payload = JSONObject()
            .put("token", token)
            .put("userId", userId)
            .put("userName", userName)
            .put("lastName", lastName)
            .put("email", email)
            .put("role", role)
            .put("apartment", apartment)
            .put("isMinor", isMinor)
            .put("parentalConsent", parentalConsent)
            .put("mustChangePassword", mustChangePassword)
            .put("legalAcceptanceRequired", legalAcceptanceRequired)
            .toString()
        SessionStorage.write(context, payload)
    }

    fun restore(context: Context): Boolean {
        val payload = try {
            SessionStorage.read(context)
        } catch (exception: GeneralSecurityException) {
            Log.e("DomuxSession", "Stored session could not be decrypted.", exception)
            SessionStorage.clear(context)
            null
        } catch (exception: IllegalArgumentException) {
            Log.e("DomuxSession", "Stored session data is malformed.", exception)
            SessionStorage.clear(context)
            null
        }
        if (payload.isNullOrBlank()) return false
        return try {
            val session = JSONObject(payload)
            token = session.optString("token").takeIf { it.isNotBlank() }
            userId = session.optInt("userId").takeIf { it > 0 }
            userName = session.optString("userName").takeIf { it.isNotBlank() }
            lastName = session.optString("lastName").takeIf { it.isNotBlank() }
            email = session.optString("email").takeIf { it.isNotBlank() }
            role = session.optString("role").takeIf { it.isNotBlank() }
            apartment = session.optString("apartment").takeIf { it.isNotBlank() }
            isMinor = session.optBoolean("isMinor", false)
            parentalConsent = session.optBoolean("parentalConsent", false)
            mustChangePassword = session.optBoolean("mustChangePassword", false)
            legalAcceptanceRequired = session.optBoolean("legalAcceptanceRequired", false)
            if (token != null && userId != null && role != null) true else {
                clear()
                SessionStorage.clear(context)
                false
            }
        } catch (exception: org.json.JSONException) {
            Log.e("DomuxSession", "Stored session JSON is invalid.", exception)
            clear()
            SessionStorage.clear(context)
            false
        }
    }

    fun clear() {
        token = null
        userId = null
        userName = null
        lastName = null
        email = null
        role = null
        apartment = null
        isMinor = false
        parentalConsent = false
        mustChangePassword = false
        legalAcceptanceRequired = false
        ComplexInfoStore.clear()
    }

    fun clear(context: Context) {
        clear()
        // Lo primero: los avisos que ya salieron en la barra no deben quedar a la vista de quien use después
        // el celular o la tablet compartida. Va antes de los pasos que podrían fallar.
        try {
            androidx.core.app.NotificationManagerCompat.from(context).cancelAll()
        } catch (exception: Exception) {
            Log.w("DomuxSession", "Could not clear shown notifications.", exception)
        }
        // También se suelta el token de avisos de este celular, aunque la sesión haya vencido y el servidor
        // ya no deje pedir la baja (401): sin token, Firebase no le entrega más avisos de la cuenta anterior.
        try {
            com.google.firebase.messaging.FirebaseMessaging.getInstance().deleteToken()
        } catch (exception: Exception) {
            Log.w("DomuxSession", "Could not release the push token.", exception)
        }
        SessionStorage.clear(context)
        // Al salir no queda nada de la unidad en el celular: ni adjuntos abiertos ni el QR compartido.
        AppTempFiles.clearAll(context)
    }

    fun updateFrom(user: UserData) {
        userId = user.id
        userName = user.name
        lastName = user.lastName
        email = user.email
        role = user.role
        apartment = user.apartment
        isMinor = user.isMinor
        parentalConsent = user.parentalConsent
        mustChangePassword = user.mustChangePassword
        legalAcceptanceRequired = user.legalAcceptanceRequired
        changeCount++
    }
}

private object SessionStorage {
    private const val preferencesName = "domux_secure_session"
    private const val sessionKey = "encrypted_session"
    private const val keyAlias = "domux_session_aes_key"
    private const val gcmTagBits = 128

    fun write(context: Context, value: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val encrypted = cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        val encoded = Base64.encodeToString(cipher.iv + encrypted, Base64.NO_WRAP)
        check(
            context.getSharedPreferences(preferencesName, Context.MODE_PRIVATE)
                .edit().putString(sessionKey, encoded).commit()
        ) { "Could not persist encrypted session." }
    }

    fun read(context: Context): String? {
        val encoded = context.getSharedPreferences(preferencesName, Context.MODE_PRIVATE)
            .getString(sessionKey, null) ?: return null
        val payload = Base64.decode(encoded, Base64.NO_WRAP)
        val ivLength = 12
        require(payload.size > ivLength) { "Encrypted session is truncated." }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.DECRYPT_MODE,
            getOrCreateKey(),
            GCMParameterSpec(gcmTagBits, payload.copyOfRange(0, ivLength))
        )
        return String(cipher.doFinal(payload.copyOfRange(ivLength, payload.size)), Charsets.UTF_8)
    }

    fun clear(context: Context) {
        check(
            context.getSharedPreferences(preferencesName, Context.MODE_PRIVATE)
                .edit().remove(sessionKey).commit()
        ) { "Could not clear encrypted session." }
    }

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = keyStore.getKey(keyAlias, null) as? SecretKey
        if (existing != null) return existing
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                keyAlias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            ).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }
}
