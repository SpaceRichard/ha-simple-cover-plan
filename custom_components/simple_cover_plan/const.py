"""Constants of SimpleCoverPlan."""

from __future__ import annotations

DOMAIN = "simple_cover_plan"
NAME = "SimpleCoverPlan"
VERSION = "0.8.0"

PANEL_URL_PATH = "simple-cover-plan"
PANEL_STATIC_URL = "/simple_cover_plan_static"

PLATFORMS = ["binary_sensor", "sensor", "switch"]

MODEL_STORAGE_KEY = f"{DOMAIN}.model"
STATE_STORAGE_KEY = f"{DOMAIN}.state"
STORAGE_VERSION = 1
STATE_SAVE_DELAY = 10

SCAN_INTERVAL_MINUTES = 1
HOLIDAY_REFRESH_DAYS = 7

SCHOOL_HOLIDAYS_API = "https://schulferien-api.de/api/v2/{year}"
STATE_CODES = ["BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH"]

EVENT_MOVED = f"{DOMAIN}_moved"
EVENT_MOVE_FAILED = f"{DOMAIN}_move_failed"

SERVICE_PAUSE = "pause"
SERVICE_RESUME = "resume"
SERVICE_REFRESH_HOLIDAYS = "refresh_holidays"
SERVICE_SET_SPECIAL_DAY = "set_special_day"

ISSUE_HOLIDAYS_UNAVAILABLE = "holidays_unavailable"
ISSUE_MISSING_COVER = "missing_cover"
ISSUE_MOVE_FAILED = "move_failed"
ISSUE_SENSOR_FAILED = "sensor_failed"
