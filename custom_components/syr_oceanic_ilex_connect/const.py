"""Constants for the Syr Oceanic i-Lex Connect integration."""

DOMAIN = "syr_oceanic_ilex_connect"

BASE_URL = "https://i-lexconnect.com"

LOGIN_ENDPOINT = "/login"
DEVICES_ENDPOINT = "/api/devices"

FRENCH_DEGREE_HARDNESS = "°fH"

DEFAULT_SCAN_INTERVAL = 30  # seconds

# The cloud regularly drops connections; wait this long before each retry.
RETRY_DELAYS = (1, 2)  # seconds

# Polls in a row that may fail before the last known values are dropped.
TOLERATED_FAILURES = 1

# While the device is "connecting", its values count as current until it has
# not reported anything new for this long.
STALE_AFTER = 30 * 60  # seconds
