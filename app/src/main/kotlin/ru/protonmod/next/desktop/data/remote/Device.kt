package ru.protonmod.next.desktop.data.remote

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.Instant
import java.time.ZoneId
import java.util.Locale

/**
 * Android device emulation, ported from DeviceInfoProvider.kt (GPL-3.0).
 * The Proton API expects the same headers / challenge frame as the mobile app.
 */
object Device {
    const val APP_VERSION = "5.21.57.0"
    private const val MANUFACTURER = "Samsung"
    private const val MODEL = "SM-S928B"
    private const val ANDROID = "14"

    fun userAgent(): String = "ProtonVPN/$APP_VERSION (Android $ANDROID; $MANUFACTURER $MODEL)"

    fun appVersionHeader(): String = "android-vpn@$APP_VERSION-dev+play"

    private fun stableDeviceHash(): Long {
        val text = "pvpn-next-win-" + System.getProperty("os.name", "") + "-" + System.getProperty("user.name", "")
        var h = 0
        for (ch in text) h = 31 * h + ch.code
        return h.toLong()
    }

    fun challengePayload(): JsonObject = buildJsonObject {
        put("Payload", buildJsonObject {
            put("vpn-android-v4-challenge-0", buildJsonObject {
                put("type", "me.proton.core.challenge.data.frame.ChallengeFrame.Device")
                put("v", APP_VERSION)
                put("appLang", Locale.getDefault().language.lowercase())
                put("timezone", ZoneId.systemDefault().id)
                put("deviceName", stableDeviceHash())
                put("regionCode", Locale.getDefault().country.uppercase().ifEmpty { "US" })
                put("timezoneOffset", -(ZoneId.systemDefault().rules.getOffset(Instant.now()).totalSeconds / 60))
                put("isJailbreak", false)
                put("preferredContentSize", "1.0")
                put("storageCapacity", 256.0)
                put("isDarkmodeOn", false)
                put("keyboards", buildJsonArray { add(JsonPrimitive("com.google.android.inputmethod.latin")) })
            })
        })
    }
}
