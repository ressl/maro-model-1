"""Constants for the MARO Model 1 Home Assistant integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "maro_model_1"
INTEGRATION_VERSION = "1.2.0"
MANUFACTURER = "MARO Coffee Engineering"
MODEL = "Model 1"

# MARO Cloud & Auth endpoints (Microsoft Entra External ID / CIAM SPA)
ENTRA_TENANT_ID = "32828e10-8c3c-45ed-af58-2f28ae89214d"
ENTRA_AUTHORITY = f"https://maroverse.ciamlogin.com/{ENTRA_TENANT_ID}"
ENTRA_CLIENT_ID = "1b1e71d6-adb5-428d-95c4-31eb8aa32cf8"
ENTRA_AUTHORIZE_URL = f"{ENTRA_AUTHORITY}/oauth2/v2.0/authorize"
ENTRA_TOKEN_URL = f"{ENTRA_AUTHORITY}/oauth2/v2.0/token"
ENTRA_REDIRECT_URI = "http://localhost:4200"
ENTRA_SPA_ORIGIN = "http://localhost:4200"
ENTRA_API_SCOPE = f"api://{ENTRA_CLIENT_ID}/Shots.Read"
ENTRA_SCOPES = f"{ENTRA_API_SCOPE} openid profile offline_access"

API_BASE_URL = "https://community-api.maro.coffee"
SHARE_BASE_URL = "https://share.maro.coffee"
FORUM_BASE_URL = "https://community.maro.coffee"
HOME_BASE_URL = "https://home.maro.coffee"

# Config entry keys
CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_ID_TOKEN = "id_token"
CONF_EXPIRES_AT = "expires_at"
CONF_AUTH_METHOD = "auth_method"
CONF_ACCOUNT_SUB = "account_sub"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_DISPLAY_NAME = "display_name"
CONF_MACHINE_IDS = "machine_ids"
CONF_CALLBACK_URL = "callback_url"

# Auth methods (credentials auto-renews past Entra's 24h SPA refresh-token cap)
AUTH_METHOD_CREDENTIALS = "credentials"
AUTH_METHOD_PKCE_SPA = "pkce_spa"

# Options keys
CONF_SCAN_INTERVAL = "scan_interval"
CONF_STATS_SCAN_INTERVAL = "stats_scan_interval"
CONF_BACKFLUSH_THRESHOLD = "backflush_threshold"
CONF_DESCALE_THRESHOLD = "descale_threshold"
CONF_SMART_PLUG_SWITCH = "smart_plug_switch"
CONF_SMART_PLUG_POWER = "smart_plug_power"
CONF_ENABLE_WRITE_ACTIONS = "enable_write_actions"

# Defaults & server-friendly polling limits
MIN_SCAN_INTERVAL = 60  # seconds (never poll faster than once per minute)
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
