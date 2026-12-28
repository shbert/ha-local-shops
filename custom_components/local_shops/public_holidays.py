"""German public holidays by federal state, without external dependencies."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

# "BY-MH" is a Bavarian municipality where Mariä Himmelfahrt is a legal holiday.
REGIONS = (
    "BW", "BY", "BY-MH", "BE", "BB", "HB", "HH", "HE", "MV",
    "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH",
)


def easter_sunday(year: int) -> date:
    """Return Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=64)
def public_holidays(year: int, region: str) -> dict[date, str]:
    """Return legal holidays of one year for a known region."""
    if region not in REGIONS:
        return {}
    state = region.split("-")[0]
    easter = easter_sunday(year)
    result = {
        date(year, 1, 1): "Neujahr",
        easter - timedelta(days=2): "Karfreitag",
        easter: "Ostersonntag",
        easter + timedelta(days=1): "Ostermontag",
        date(year, 5, 1): "Tag der Arbeit",
        easter + timedelta(days=39): "Christi Himmelfahrt",
        easter + timedelta(days=49): "Pfingstsonntag",
        easter + timedelta(days=50): "Pfingstmontag",
        date(year, 10, 3): "Tag der Deutschen Einheit",
        date(year, 12, 25): "1. Weihnachtsfeiertag",
        date(year, 12, 26): "2. Weihnachtsfeiertag",
    }
    if state in {"BW", "BY", "ST"}:
        result[date(year, 1, 6)] = "Heilige Drei Könige"
    if state in {"BE", "MV"}:
        result[date(year, 3, 8)] = "Internationaler Frauentag"
    if state in {"BW", "BY", "HE", "NW", "RP", "SL"}:
        result[easter + timedelta(days=60)] = "Fronleichnam"
    if state == "SL" or region == "BY-MH":
        result[date(year, 8, 15)] = "Mariä Himmelfahrt"
    if state == "TH":
        result[date(year, 9, 20)] = "Weltkindertag"
    if state in {"BB", "HB", "HH", "MV", "NI", "SN", "ST", "SH", "TH"}:
        result[date(year, 10, 31)] = "Reformationstag"
    if state in {"BW", "BY", "NW", "RP", "SL"}:
        result[date(year, 11, 1)] = "Allerheiligen"
    if state == "SN":
        before = date(year, 11, 22)
        result[before - timedelta(days=(before.weekday() - 2) % 7)] = "Buß- und Bettag"
    return result


def holiday_name(day: date, region: str | None) -> str | None:
    """Return the holiday name for a day, or None on ordinary days."""
    return public_holidays(day.year, region).get(day) if region else None
