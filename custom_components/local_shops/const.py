"""Constants for Local Shops."""

DOMAIN = "local_shops"
CONF_CALENDAR_URL = "calendar_url"
CONF_REFRESH_HOURS = "refresh_hours"
CONF_CITY_NAME = "city_name"
CONF_HOLIDAY_REGION = "holiday_region"
EVENT_NOTICE = "local_shops_notice"
DEFAULT_CITY_NAME = ""
PLATFORMS = ["sensor", "button", "calendar"]
PANEL_URL_PATH = "local-shops"
PANEL_MODULE_URL = "/local_shops_static/local-shops-panel.js?v=0.9.1"
STORAGE_KEY = "local_shops.inbox"
STORAGE_VERSION = 1
DOMAIN_STORAGE_KEY = "local_shops.domain"
DOMAIN_STORAGE_VERSION = 1
DEFAULT_REFRESH_HOURS = 12
MIN_REFRESH_HOURS = 1
MAX_REFRESH_HOURS = 168
UPLOAD_DIRECTORY = "local_shops_uploads"
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

ALLOWED_CONTENT_TYPES = {
    "image/gif": ".gif",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
