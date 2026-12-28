"""
display_history.py — Reads daily history from engine.db for chart rendering.

SQLite WAL mode allows safe concurrent reads while engine writes.
Returns per-minute RMS + env data for the React chart component.
"""

import datetime
import logging
import sqlite3

log = logging.getLogger("display_history")

_db_path: str = ""
_conn:    sqlite3.Connection | None = None


def init(db_path: str):
    global _db_path, _conn
    _db_path = db_path
    try:
        _conn = sqlite3.connect(db_path, check_same_thread=False)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.row_factory = sqlite3.Row
        log.info(f"History DB opened: {db_path}")
    except Exception as e:
        log.warning(f"Could not open history DB: {e} — charts will be empty")
        _conn = None


def get_daily_history(sensor_id: str, date: str = None) -> list[dict]:
    """
    Return [{minute, vib_rms, temp_c, humidity}, ...] for one sensor + date.
    Date defaults to today. Returns empty list if DB unavailable.
    """
    if _conn is None:
        return []
    if date is None:
        date = datetime.date.today().strftime("%Y-%m-%d")
    try:
        cur = _conn.execute(
    """SELECT minute_of_day, vib_rms, vib_peak, dominant_hz,
              temp_c, humidity, alarm, warn
       FROM history_time
       WHERE sensor_id = ? AND date = ?
       ORDER BY minute_of_day""",
            (sensor_id, date),
        )
        
        return [
    {
        "minute":       row["minute_of_day"],
        "vib_rms":      row["vib_rms"],
        "vib_peak":     row["vib_peak"],
        "dominant_hz":  row["dominant_hz"],
        "temp_c":       row["temp_c"],
        "humidity":     row["humidity"],
        "alarm":        bool(row["alarm"]),
        "warn":         bool(row["warn"]),
    }
    for row in cur.fetchall()
]
    except Exception as e:
        log.warning(f"History query error: {e}")
        return []


def get_fan_daily_history(sensor_id: str, date: str = None) -> list[dict]:
    """
    Return per-minute fan history from fan_history for one fan + date:
    [{minute, temp_c, humidity, baseline_temp_c, baseline_humidity,
      relay_on, trigger_reason, fan_seconds_this_hour}, ...]
    """
    if _conn is None:
        return []
    if date is None:
        date = datetime.date.today().strftime("%Y-%m-%d")
    try:
        cur = _conn.execute(
            """SELECT minute_of_day, temp_c, humidity,
                      baseline_temp_c, baseline_humidity,
                      relay_on, trigger_reason, fan_seconds_this_hour
               FROM fan_history
               WHERE sensor_id = ? AND date = ?
               ORDER BY minute_of_day""",
            (sensor_id, date),
        )
        return [
            {
                "minute":                row["minute_of_day"],
                "temp_c":                row["temp_c"],
                "humidity":              row["humidity"],
                "baseline_temp_c":       row["baseline_temp_c"],
                "baseline_humidity":     row["baseline_humidity"],
                "relay_on":              bool(row["relay_on"]),
                "trigger_reason":        row["trigger_reason"],
                "fan_seconds_this_hour": row["fan_seconds_this_hour"],
            }
            for row in cur.fetchall()
        ]
    except Exception as e:
        log.warning(f"Fan history query error: {e}")
        return []


def get_fan_ids() -> list[str]:
    """All fan nodes known to the engine (fan_devices table)."""
    if _conn is None:
        return []
    try:
        cur = _conn.execute("SELECT sensor_id FROM fan_devices ORDER BY sensor_id")
        return [row["sensor_id"] for row in cur.fetchall()]
    except Exception as e:
        log.warning(f"Fan list query error: {e}")
        return []


def get_available_dates(sensor_id: str) -> list[str]:
    """Return list of dates that have history for a sensor."""
    if _conn is None:
        return []
    try:
        cur = _conn.execute(
            "SELECT DISTINCT date FROM history_time WHERE sensor_id=? ORDER BY date DESC",
            (sensor_id,),
        )
        return [row["date"] for row in cur.fetchall()]
    except Exception as e:
        log.warning(f"Dates query error: {e}")
        return []
