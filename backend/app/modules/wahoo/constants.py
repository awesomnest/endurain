"""Wahoo Cloud API constants and configuration defaults."""

PROVIDER_NAME = "wahoo"

#: Base URL of the Wahoo Cloud API v1.
API_BASE_URL = "https://api.wahooligan.com"

#: OAuth 2.0 endpoints on Wahoo Cloud API.
AUTHORIZE_PATH = "/oauth/authorize"
TOKEN_PATH = "/oauth/token"  # noqa: S105

#: REST API v1 endpoints on Wahoo Cloud API.
USER_PATH = "/v1/user"
WORKOUTS_PATH = "/v1/workouts"
PERMISSIONS_PATH = "/v1/permissions"

#: Space-separated OAuth scopes required to read user profile and workouts offline.
OAUTH_SCOPES = ("user_read", "workouts_read", "offline_data")
OAUTH_SCOPE_STRING = " ".join(OAUTH_SCOPES)

#: Explicit timeouts (seconds) for Wahoo API calls and FIT file downloads.
HTTP_TIMEOUT_SECONDS = 30
DOWNLOAD_TIMEOUT_SECONDS = 60

#: Seconds a user has to complete the Wahoo consent screen before the one-time state expires.
OAUTH_STATE_TTL_SECONDS = 10 * 60

#: Randomness and minimum length for server-issued OAuth state tokens.
OAUTH_STATE_BYTES = 32
OAUTH_STATE_MIN_LENGTH = 32

#: Prefix applied to OAuth state tokens initiated by mobile apps for callback deep-link handoff.
MOBILE_HANDOFF_STATE_PREFIX = "mob."

#: Refresh an access token proactively when it expires within this many seconds.
TOKEN_REFRESH_LEEWAY_SECONDS = 5 * 60

#: Fallback back-off (seconds) when a 429 response carries no usable Retry-After header.
DEFAULT_RATE_LIMIT_RETRY_SECONDS = 60

#: Pagination defaults and safety cap when walking `/v1/workouts`.
DEFAULT_WORKOUTS_PER_PAGE = 30
MAX_WORKOUT_PAGES = 100

#: Maximum FIT download size accepted from Wahoo (50 MiB).
MAX_FIT_FILE_BYTES = 50 * 1024 * 1024
