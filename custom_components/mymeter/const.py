"""Constants for the MyMeter integration."""

from datetime import timedelta

DOMAIN = "mymeter"

CONF_REMEMBER_ME = "remember_me"
CONF_TIMEZONE = "timezone"
CONF_METER_ID = "meter_id"
CONF_INTERVAL_ID = "interval_id"
CONF_USAGE_TYPE_ID = "usage_type_id"
CONF_HISTORY_DAYS = "history_days"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_HISTORY_DAYS = 30
DEFAULT_SCAN_INTERVAL = timedelta(hours=1)

MIN_HISTORY_DAYS = 1
MAX_HISTORY_DAYS = 365

MIN_SCAN_INTERVAL = 900
MAX_SCAN_INTERVAL = 86400

UPDATE_LOOKBACK_DAYS = 30
