"""Configuration. Everything can be overridden with environment variables (12-factor style)."""
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.environ.get("SAR_DB", os.path.join(BASE_DIR, "data", "incidents.db"))


class Config:
    DB_PATH = DB_PATH
    MAX_CONTENT_LENGTH = int(os.environ.get("SAR_MAX_BODY_BYTES", 256 * 1024))   # 256 kB request cap
    RATE_LIMIT_PER_MIN = int(os.environ.get("SAR_RATE_LIMIT", 60))               # per client IP, heavy endpoints
    JSON_SORT_KEYS = False
    DEBUG = os.environ.get("SAR_DEBUG", "0") == "1"
    TESTING = False
