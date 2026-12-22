"""Local application settings. Importing this module never creates files."""
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MARKET_FILE = ROOT / "data" / "btc.csv.gz"
DB_FILE = ROOT / "runtime" / "backtests.sqlite"
STATIC_DIR = ROOT / "static"


def log_level():
    """Read the console log level at startup. Ignore unsupported values."""
    level = os.getenv("FA_LOG_LEVEL", "INFO").strip().upper()
    return level if level in {"INFO", "WARNING", "ERROR"} else "INFO"
