"""Shared paths and business constants for the Zippto Night Owl analysis."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"
SQL_DIR = ROOT / "sql"

LAUNCH_TS_IST = "2026-09-28 00:00:00"   # night delivery launch (week 9)
NIGHT_START_HOUR, NIGHT_END_HOUR = 0, 4  # night = [00:00, 04:00) IST
IST_OFFSET_HOURS = 5.5                   # legacy_pos stamps UTC ("...Z"); app stamps IST

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

COSTS = json.loads((DATA_DIR / "cost_sheet.json").read_text())
