"""Constants for the Immich photo integration module."""

from types import MappingProxyType

#: Default padding in minutes applied before and after an activity time window.
DEFAULT_TIME_BUFFER_MINUTES = 5

#: Allowed inclusive bounds for the activity time-window buffer in minutes.
MIN_TIME_BUFFER_MINUTES = 0
MAX_TIME_BUFFER_MINUTES = 60

#: Maximum number of Immich assets requested per single-activity lookup.
SEARCH_PAGE_SIZE = 50

#: Maximum concurrent Immich search requests issued per batch feed-summary call.
BATCH_SEARCH_MAX_WORKERS = 6

#: Maximum number of activity IDs accepted by the batch photo-summaries endpoint.
MAX_BATCH_ACTIVITY_IDS = 50

#: Maximum number of signed preview thumbnail URLs returned per activity summary.
MAX_SUMMARY_THUMBNAILS = 3

#: Fallback activity duration in seconds when an activity lacks both end_time and durations.
DEFAULT_ACTIVITY_DURATION_SECONDS = 3600

#: HTTP timeouts (in seconds) for Immich API calls.
TEST_REQUEST_TIMEOUT_SECONDS = 8.0
API_REQUEST_TIMEOUT_SECONDS = 15.0
ASSET_DOWNLOAD_TIMEOUT_SECONDS = 30.0

#: Chunk size (in bytes) when streaming image downloads from Immich.
DOWNLOAD_CHUNK_SIZE_BYTES = 64 * 1024

#: Signed capability token lifetime and bucket width for proxied Immich asset URLs.
ASSET_SIGNING_SALT = "immich-asset"
ASSET_TOKEN_MAX_AGE_SECONDS = 60 * 60
ASSET_TOKEN_BUCKET_SECONDS = 15 * 60

#: Browser private cache window for proxied Immich assets (seconds).
ASSET_CACHE_MAX_AGE_SECONDS = 300

#: Supported proxied asset variants.
VARIANT_THUMBNAIL = "thumbnail"
VARIANT_ORIGINAL = "original"
VALID_ASSET_VARIANTS = frozenset({VARIANT_THUMBNAIL, VARIANT_ORIGINAL})

#: Allowed image MIME types returned by the Immich asset proxy (sanitized allow-list).
ALLOWED_PROXY_IMAGE_MEDIA_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/avif",
        "image/heic",
        "image/heif",
    }
)

#: Fallback media type when Immich returns an absent or non-allowlisted Content-Type.
DEFAULT_PROXY_IMAGE_MEDIA_TYPE = "image/jpeg"

#: Mapping from allow-listed uploadable image MIME types to canonical file extensions.
MEDIA_TYPE_TO_EXTENSION = MappingProxyType(
    {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
)
