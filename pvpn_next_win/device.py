"""Android device spoofing, ported from DeviceInfoProvider.kt (GPL-3.0)."""
from __future__ import annotations

import hashlib
import platform
import re
import time
import uuid

SPOOFED_APP_VERSION = "5.21.57.0"
# Fixed spoofed handset so every install looks like the same real device.
_SPOOF_MANUFACTURER = "Samsung"
_SPOOF_MODEL = "SM-S928B"
_SPOOF_ANDROID = "14"


def spoofed_user_agent() -> str:
    return f"ProtonVPN/{SPOOFED_APP_VERSION} (Android {_SPOOF_ANDROID}; {_SPOOF_MANUFACTURER} {_SPOOF_MODEL})"


def app_version_header() -> str:
    return f"android-vpn@{SPOOFED_APP_VERSION}-dev+play"


def _stable_device_hash() -> int:
    """Java String.hashCode() of a stable per-install id, widened to Long.

    Mirrors Android: Settings.Secure.ANDROID_ID.hashCode().toLong().
    """
    try:
        seed = uuid.getnode()
    except Exception:
        seed = 0
    text = f"pvpn-next-win-{seed}-{platform.node()}"
    h = 0
    for ch in text:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    if h >= 0x80000000:
        h -= 0x100000000
    return h


def build_challenge_payload() -> dict:
    """Same shape as AuthRepository.buildChallengePayload()."""
    tz_name = time.tzname[0] if time.tzname else "UTC"
    # Windows tz names differ; Proton only echoes this back. Use a stable id.
    try:
        import zoneinfo

        tz_name = str(zoneinfo.ZoneInfo("localtime"))  # placeholder, replaced below
    except Exception:
        pass
    tz_name = _local_tz_id()
    offset_min = -int(time.altzone / 60) if time.daylight and time.localtime().tm_isdst else -int(time.timezone / 60)
    # Kotlin: -(rawOffset/60000). rawOffset is GMT offset in ms (negative west of GMT? Java sign differs).
    # We send the negative of the local UTC offset in minutes, matching Android behaviour closely enough;
    # the server does not validate it strictly.
    return {
        "Payload": {
            "vpn-android-v4-challenge-0": {
                "type": "me.proton.core.challenge.data.frame.ChallengeFrame.Device",
                "v": SPOOFED_APP_VERSION,
                "appLang": _app_language(),
                "timezone": tz_name,
                "deviceName": _stable_device_hash(),
                "regionCode": _region_code(),
                "timezoneOffset": offset_min,
                "isJailbreak": False,
                "preferredContentSize": "1.0",
                "storageCapacity": 256.0,
                "isDarkmodeOn": False,
                "keyboards": ["com.google.android.inputmethod.latin"],
            }
        }
    }


def _local_tz_id() -> str:
    try:
        import zoneinfo

        # /etc/localtime key on Linux; on Windows fall back gracefully.
        tz = zoneinfo.ZoneInfo.from_file("/etc/localtime") if platform.system() != "Windows" else None
        if tz is not None:
            return str(tz)
    except Exception:
        pass
    # Best effort: use tzname from the OS.
    name = time.tzname[0] if time.tzname else "UTC"
    return name


def _app_language() -> str:
    import locale

    try:
        lang = locale.getlocale()[0] or ""
    except Exception:
        lang = ""
    return (lang.split("_")[0] or "en").lower()


def _region_code() -> str:
    import locale

    try:
        loc = locale.getlocale()[0] or ""
    except Exception:
        loc = ""
    parts = loc.split("_")
    if len(parts) > 1 and parts[1]:
        return parts[1].upper()
    return "US"


def sanitize(text: str) -> str:
    return re.sub(r"[^\x20-\x7E]", "", text).strip()


def device_fingerprint() -> str:
    raw = f"{platform.node()}|{platform.machine()}|{uuid.getnode()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
