"""Pure status calculation for Local Shops."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any


def _minutes(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def _market_intervals(day: date) -> list[list[str]]:
    if day.weekday() == 2:
        return [["08:00", "13:00"]]
    if day.weekday() == 5:
        summer = 4 <= day.month <= 10
        return [["08:00", "14:00" if summer else "13:00"]]
    return []


def _fact_on(facts: list[dict[str, Any]], shop_id: str, kind: str, day: date) -> dict[str, Any] | None:
    key = day.isoformat()
    return next((fact for fact in facts if fact["shop_id"] == shop_id and fact["type"] == kind and fact.get("status", "active") == "active" and fact["start"] <= key <= fact["end"]), None)


def intervals_for(shop: dict[str, Any], day: date, facts: list[dict[str, Any]]) -> tuple[list[list[str]], dict[str, Any] | None, dict[str, Any] | None]:
    """Return effective intervals plus applicable closure/special fact."""
    closure = _fact_on(facts, shop["id"], "closure", day)
    special = _fact_on(facts, shop["id"], "special_opening", day)
    changed = _fact_on(facts, shop["id"], "changed_hours", day)
    if special:
        return special.get("intervals", []), closure, special
    if closure:
        return [], closure, None
    if changed:
        return changed.get("intervals", []), None, None
    if shop.get("schedule_kind") == "weekly_market":
        return _market_intervals(day), None, None
    return shop.get("schedule", {}).get(str(day.isoweekday()), []), None, None


def _intersect(left: list[list[str]], right: list[list[str]]) -> list[list[str]]:
    result = []
    for first in left:
        for second in right:
            start, end = max(first[0], second[0]), min(first[1], second[1])
            if start < end:
                result.append([start, end])
    return result


def _next_opening(shop: dict[str, Any], now: datetime, domain: dict[str, Any]) -> tuple[date, str] | None:
    shops = {item["id"]: item for item in domain["shops"]}
    parent_id = next((rel["parent_id"] for rel in domain["relationships"] if rel["shop_id"] == shop["id"] and rel["type"] in ("availability_parent", "venue_parent")), None)
    for offset in range(400):
        day = now.date() + timedelta(days=offset)
        intervals, _, _ = intervals_for(shop, day, domain["facts"])
        if parent_id:
            parent_intervals, _, _ = intervals_for(shops[parent_id], day, domain["facts"])
            intervals = _intersect(intervals, parent_intervals)
        for start, _ in intervals:
            if offset or now.hour * 60 + now.minute < _minutes(start):
                return day, start
    return None


def _relative(day: date, today: date) -> str:
    delta = (day - today).days
    if delta == 0:
        return "heute"
    if delta == 1:
        return "morgen"
    weekdays = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
    return f"{weekdays[day.weekday()]}, {day:%d.%m.}"


def shop_state(shop: dict[str, Any], now: datetime, domain: dict[str, Any]) -> dict[str, Any]:
    """Calculate presentation state without persisting derived prose."""
    if shop.get("status_override"):
        return {"status": shop["status_override"], "statusText": shop["status_text"], "next": shop["next_text"], "availableToday": False}
    intervals, closure, special = intervals_for(shop, now.date(), domain["facts"])
    shops = {item["id"]: item for item in domain["shops"]}
    parent_id = next((rel["parent_id"] for rel in domain["relationships"] if rel["shop_id"] == shop["id"] and rel["type"] in ("availability_parent", "venue_parent")), None)
    if parent_id:
        parent_intervals, _, _ = intervals_for(shops[parent_id], now.date(), domain["facts"])
        intervals = _intersect(intervals, parent_intervals)
    current_minutes = now.hour * 60 + now.minute
    current = next((item for item in intervals if _minutes(item[0]) <= current_minutes < _minutes(item[1])), None)
    upcoming = next((item for item in intervals if current_minutes < _minutes(item[0])), None)
    last = intervals[-1] if intervals else None
    following = _next_opening(shop, now, domain)
    next_text = f"Öffnet {_relative(following[0], now.date())} um {following[1]}" if following else "Nächste Öffnung unbekannt"
    if current:
        return {"status": "special" if special else "open", "statusText": f"{'Sonderöffnung · ' if special else 'Jetzt geöffnet · '}bis {current[1]}", "next": f"Zeit angenommen aus regulär {current[0]}–{current[1]}" if special and special.get("assumed") else f"Heute {current[0]}–{current[1]}", "availableToday": True}
    if upcoming:
        return {"status": "special" if special else "open", "statusText": f"Öffnet heute um {upcoming[0]}", "next": "Sonderöffnung · Zeit aus regulären Stunden angenommen" if special and special.get("assumed") else f"Heute bis {upcoming[1]}", "availableToday": True}
    if last:
        return {"status": "special" if special else "closed", "statusText": f"{'Sonderöffnung beendet' if special else 'Heute geöffnet gewesen'} · bis {last[1]}", "next": next_text, "availableToday": True}
    if closure:
        return {"status": "closed", "statusText": f"Geschlossen · {closure['reason']}", "next": next_text, "availableToday": False}
    return {"status": "closed", "statusText": "Heute regulär geschlossen", "next": next_text, "availableToday": False}


def public_shops(domain: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    """Return shops enriched with transient status and source counts."""
    counts: dict[str, int] = {}
    for source in domain["sources"]:
        if shop_id := source.get("shop_id"):
            counts[shop_id] = counts.get(shop_id, 0) + 1
    result = []
    for shop in domain["shops"]:
        public = {key: value for key, value in shop.items() if key not in ("schedule", "schedule_kind", "status_override", "status_text", "next_text")}
        public["weeklySchedule"] = shop.get("schedule", {})
        public["scheduleKind"] = shop.get("schedule_kind")
        public["sources"] = counts.get(shop["id"], 0)
        public.update(shop_state(shop, now, domain))
        public["openNow"] = public["statusText"].startswith(("Jetzt geöffnet", "Sonderöffnung ·"))
        attendance = _fact_on(
            domain["facts"], shop["id"], "observed_attendance", now.date()
        )
        if attendance:
            public["status"] = "observed"
            public["statusText"] = (
                "Heute vor Ort bestätigt"
                if now.hour * 60 + now.minute < 14 * 60
                else "Heute da gewesen · Markt bis 14:00"
            )
        result.append(public)
    return result
