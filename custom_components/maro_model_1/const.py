"""Constants for the MARO Model 1 Home Assistant integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "maro_model_1"
INTEGRATION_VERSION = "2.8.2"
MANUFACTURER = "MARO Coffee Engineering"
MODEL = "Model 1"

# MARO Cloud & Auth endpoints (Microsoft Entra External ID / CIAM SPA)
ENTRA_TENANT_ID = "32828e10-8c3c-45ed-af58-2f28ae89214d"
ENTRA_AUTHORITY = f"https://maroverse.ciamlogin.com/{ENTRA_TENANT_ID}"
ENTRA_CLIENT_ID = "1b1e71d6-adb5-428d-95c4-31eb8aa32cf8"
ENTRA_AUTHORIZE_URL = f"{ENTRA_AUTHORITY}/oauth2/v2.0/authorize"
ENTRA_TOKEN_URL = f"{ENTRA_AUTHORITY}/oauth2/v2.0/token"
ENTRA_REDIRECT_URI = "https://home.maro.coffee/redirect.html"
ENTRA_SPA_ORIGIN = "https://home.maro.coffee"
ENTRA_API_SCOPE = f"api://{ENTRA_CLIENT_ID}/Shots.Read"
ENTRA_SCOPES = f"{ENTRA_API_SCOPE} openid profile offline_access"

API_BASE_URL = "https://community-api.maro.coffee"
SHARE_BASE_URL = "https://share.maro.coffee"
FORUM_BASE_URL = "https://community.maro.coffee"
HOME_BASE_URL = "https://home.maro.coffee"

# Config entry keys — Local REST API (Firmware 2.2+)
CONF_LOCAL_HOST = "local_host"
CONF_LOCAL_API_TOKEN = "local_api_token"
CONF_LOCAL_VERIFY_SSL = "local_verify_ssl"
CONF_LOCAL_CERTIFICATE = "local_certificate"
CONF_LOCAL_MAC = "local_mac"
CONF_ADD_CLOUD = "add_cloud"

# Config entry keys — MARO Home Cloud (Optional)
CONF_CLOUD_PAUSED = "cloud_paused"
CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_ID_TOKEN = "id_token"
CONF_EXPIRES_AT = "expires_at"
CONF_AUTH_METHOD = "auth_method"
CONF_ACCOUNT_SUB = "account_sub"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_SESSION_COOKIES = "session_cookies"
CONF_OTP_CODE = "otp_code"
CONF_DISPLAY_NAME = "display_name"
CONF_MACHINE_IDS = "machine_ids"
CONF_CALLBACK_URL = "callback_url"

# Auth methods (credentials auto-renews past Entra's 24h SPA refresh-token cap)
AUTH_METHOD_CREDENTIALS = "credentials"
AUTH_METHOD_PKCE_SPA = "pkce_spa"

# Options keys
CONF_LOCAL_SCAN_INTERVAL = "local_scan_interval"
CONF_LOCAL_ADAPTIVE_POLLING = "local_adaptive_polling"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_STATS_SCAN_INTERVAL = "stats_scan_interval"
CONF_BACKFLUSH_THRESHOLD = "backflush_threshold"
CONF_DESCALE_THRESHOLD = "descale_threshold"
CONF_SMART_PLUG_SWITCH = "smart_plug_switch"
CONF_SMART_PLUG_POWER = "smart_plug_power"
CONF_ENABLE_WRITE_ACTIONS = "enable_write_actions"

# Defaults & polling limits
MIN_LOCAL_SCAN_INTERVAL = 2  # seconds (LAN local REST API status poll)
DEFAULT_LOCAL_SCAN_INTERVAL = 10  # seconds
MAX_LOCAL_SCAN_INTERVAL = 300  # seconds
LOCAL_FAST_SCAN_INTERVAL = 2  # seconds while brewing/preheating/active (adaptive polling)
LOCAL_IDLE_SCAN_INTERVAL = 30  # seconds while sleeping/offline (adaptive polling)
LOCAL_PROFILES_REFRESH_INTERVAL = 60  # seconds between background /api/profiles refreshes
LOCAL_REQUEST_TIMEOUT_SECONDS = 8
LOCAL_TOLERATED_FAILURES = 3  # consecutive failed polls tolerated before marking offline/unavailable
LOCAL_MIN_OFFLINE_SECONDS = 25  # minimum unreachable duration before marking offline on fast polls
LOCAL_OFFLINE_AFTER_SECONDS = 120  # max seconds unreachable before transitioning status to offline
LOCAL_CERTIFICATE_WARNING_DAYS = 30  # days before TLS cert expiry to raise a HA Repair warning
LOCAL_SLEEP_CLOUD_GRACE_SECONDS = 180  # grace period after sleeping before cloud poll throttles
POST_BREW_CLOUD_SYNC_DELAYS: tuple[int, ...] = (8, 22)  # seconds after brewing ends to check cloud

MIN_SCAN_INTERVAL = 60  # seconds (never poll cloud faster than once per minute)
DEFAULT_SCAN_INTERVAL = 300  # seconds (5 min lightweight change-detection probe)
MIN_STATS_SCAN_INTERVAL = 900  # seconds (15 min minimum for lifetime stats)
DEFAULT_STATS_SCAN_INTERVAL = 3600  # seconds (1 hour: machine stats refresh when idle)
SLOW_TIER_INTERVAL = timedelta(hours=24)  # changelog, latest video & lazy catalog TTL
SMART_PLUG_OFF_GRACE_SECONDS = 180  # keep checking briefly after plug turns off
SMART_PLUG_OFF_POLL_INTERVAL = 3600  # seconds (1 hour heartbeat while machine is off)
MANUAL_REFRESH_COOLDOWN_SECONDS = 30  # throttle x-force-refresh manual button presses
ETAG_CACHE_SIZE = 64
DEFAULT_RATE_LIMIT_BACKOFF_SECONDS = 60
MAX_RATE_LIMIT_BACKOFF_SECONDS = 900
DEFAULT_BACKFLUSH_THRESHOLD = 100
DEFAULT_DESCALE_THRESHOLD = 500
MAX_DATE_RANGE_DAYS = 100
RECENT_SHOTS_LIMIT = 20
SHOT_DETAIL_CACHE_SIZE = 50
TOKEN_REFRESH_BUFFER_SECONDS = 120
REQUEST_TIMEOUT_SECONDS = 20

# Events
EVENT_NEW_SHOT = f"{DOMAIN}_new_shot"
EVENT_STATUS_CHANGED = f"{DOMAIN}_status_changed"

# Local REST API v1 constants (Firmware 2.2+)
LOCAL_ACTION_PREHEAT = "preheat"
LOCAL_ACTION_SLEEP = "sleep"
LOCAL_ACTIONS: tuple[str, ...] = (LOCAL_ACTION_PREHEAT, LOCAL_ACTION_SLEEP)
# Firmware 2.2.2+: takes a temperature and is only offered once the machine reports its heaters
LOCAL_ACTION_SET_CUP_TRAY = "set_cup_tray"
LOCAL_CUP_TRAY_MAX_TEMPERATURE = 55  # °C, the machine treats 30 and below as off

LOCAL_MACHINE_STATUSES: tuple[str, ...] = (
    "sleeping",
    "starting",
    "idle",
    "circulating",
    "brewing",
    "cleaning",
    "hotwater",
    "steaming",
    "cooling",
    "flushing",
    "water_empty",
    "water_full",
    "preheating",
    "preheated",
    "panic",
    "shutting_down",
    "service",
    "offline",
)
LOCAL_PROFILE_MODES: tuple[str, ...] = ("explorer", "expert", "extreme")
LOCAL_ASLEEP_STATUSES: frozenset[str] = frozenset({"sleeping", "shutting_down", "offline"})
LOCAL_SLEEP_THROTTLE_STATUSES: frozenset[str] = frozenset({"sleeping", "shutting_down"})
LOCAL_FAST_POLL_STATUSES: frozenset[str] = frozenset(
    {
        "brewing",
        "circulating",
        "preheating",
        "starting",
        "flushing",
        "steaming",
        "hotwater",
        "cleaning",
    }
)
LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES: frozenset[str] = frozenset({"idle", "preheated"})
LOCAL_READY_STATUSES: frozenset[str] = frozenset({"idle", "preheated"})
LOCAL_BREWING_STATUSES: frozenset[str] = frozenset({"brewing", "circulating"})
LOCAL_CONTROLLABLE_STATUSES: frozenset[str] = frozenset(
    {"idle", "sleeping", "preheating", "preheated"}
)
LOCAL_BUSY_STATUSES: frozenset[str] = frozenset(
    {
        "starting",
        "circulating",
        "brewing",
        "cleaning",
        "hotwater",
        "steaming",
        "cooling",
        "flushing",
        "shutting_down",
        "service",
    }
)

# Frontend resource
FRONTEND_URL_BASE = f"/{DOMAIN}"
FRONTEND_CARD_FILENAME = "maro-model-1-cards.js"
FRONTEND_CARD_URL = f"{FRONTEND_URL_BASE}/{FRONTEND_CARD_FILENAME}?v={INTEGRATION_VERSION}"

# UI Modes
UI_MODE_LABELS: dict[int, str] = {
    0: "explorer",
    1: "expert",
    2: "extreme",
}


def ui_mode_label(value: object) -> str:
    """Name a shot's mode. Missing, null and unknown values keep the machine default."""
    try:
        mode = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        mode = 0
    return UI_MODE_LABELS.get(mode, UI_MODE_LABELS[0])


# Enum option sets
GRIND_FEEDBACK_OPTIONS = [
    "coarser",
    "ok_coarser",
    "perfect",
    "ok_finer",
    "finer",
]

RATIO_CATEGORIES = [
    "ristretto",
    "normale",
    "lungo",
    "allonge",
]

FLOW_CATEGORIES = [
    "restricted",
    "typical",
    "strong",
    "turbo",
]

CHANNELING_LEVELS = [
    "low",
    "moderate",
    "high",
    "severe",
]

TARGET_MATCH_LEVELS = [
    "close",
    "slightly_off",
    "far_off",
]
