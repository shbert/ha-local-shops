"""Pure status calculation for Local Shops."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from .public_holidays import holiday_name

AUTO_PROVENANCE = "auto_web"
SCHEDULE_FACTS = ("special_opening", "closure", "changed_hours")
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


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


def _schedule_facts_on(facts: list[dict[str, Any]], shop_id: str, day: date) -> dict[str, dict[str, Any]]:
    """Return schedule facts by kind; anything entered by a person beats auto-detected ones."""
    key = day.isoformat()
    active = [
        fact for fact in facts
        if fact["shop_id"] == shop_id and fact["type"] in SCHEDULE_FACTS
        and fact.get("status", "active") == "active" and fact["start"] <= key <= fact["end"]
    ]
    manual = [fact for fact in active if fact.get("provenance") != AUTO_PROVENANCE]
    result: dict[str, dict[str, Any]] = {}
    for fact in manual or active:
        result.setdefault(fact["type"], fact)
    return result


def _regular_intervals(shop: dict[str, Any], day: date) -> list[list[str]]:
    if shop.get("schedule_kind") == "weekly_market":
        return _market_intervals(day)
    return shop.get("schedule", {}).get(str(day.isoweekday()), [])


def _moved_market(shop: dict[str, Any], day: date, facts: list[dict[str, Any]], region: str | None) -> dict[str, Any] | None:
    """Return the market day that a holiday moves onto this preceding working day."""
    if shop.get("schedule_kind") != "weekly_market" or day.weekday() == 6 or holiday_name(day, region):
        return None
    candidate = day + timedelta(days=1)
    while (name := holiday_name(candidate, region)) or candidate.weekday() == 6:
        intervals = _market_intervals(candidate)
        # An explicit entry for the holiday means the real arrangement is already known.
        if name and intervals and not _schedule_facts_on(facts, shop["id"], candidate):
            return {"type": "special_opening", "intervals": intervals, "reason": f"vorverlegt wegen {name}", "derived": True}
        candidate += timedelta(days=1)
    return None


def intervals_for(shop: dict[str, Any], day: date, facts: list[dict[str, Any]], region: str | None = None) -> tuple[list[list[str]], dict[str, Any] | None, dict[str, Any] | None]:
    """Return effective intervals plus applicable closure/special fact."""
    region = shop.get("holiday_region") or region
    found = _schedule_facts_on(facts, shop["id"], day)
    closure, special, changed = found.get("closure"), found.get("special_opening"), found.get("changed_hours")
    if special:
        return special.get("intervals", []), closure, special
    if closure:
        return [], closure, None
    if changed:
        return changed.get("intervals", []), None, None
    regular = _regular_intervals(shop, day)
    if holiday := holiday_name(day, region):
        return [], {"type": "closure", "reason": holiday, "derived": True} if regular else None, None
    if not regular and (moved := _moved_market(shop, day, facts, region)):
        return moved["intervals"], None, moved
    if region and (day.month, day.day) == (12, 24):
        # German shop-closing law ends retail trading at 14:00 on Christmas Eve.
        return _intersect(regular, [["00:00", "14:00"]]), None, None
    return regular, None, None


def _parent(shop: dict[str, Any], domain: dict[str, Any]) -> dict[str, Any] | None:
    parent_id = next((rel["parent_id"] for rel in domain["relationships"] if rel["shop_id"] == shop["id"] and rel["type"] in ("availability_parent", "venue_parent")), None)
    return next((item for item in domain["shops"] if item["id"] == parent_id), None)


def effective_intervals(shop: dict[str, Any], day: date, domain: dict[str, Any]) -> tuple[list[list[str]], dict[str, Any] | None, dict[str, Any] | None]:
    """Apply facts, holidays, and the parent market or venue to one day."""
    region, facts = domain.get("holiday_region"), domain["facts"]
    intervals, closure, special = intervals_for(shop, day, facts, region)
    if parent := _parent(shop, domain):
        parent_intervals, parent_closure, parent_special = intervals_for(parent, day, facts, region)
        if shop.get("schedule_kind") == parent.get("schedule_kind") == "weekly_market" and not _schedule_facts_on(facts, shop["id"], day):
            return parent_intervals, parent_closure, parent_special
        if special and not special.get("derived") and (parent_closure or {}).get("derived"):
            # A shop announcing holiday opening knows better than the calculated venue closure.
            return intervals, closure, special
        limited = _intersect(intervals, parent_intervals)
        if intervals and not limited:
            closure, special = closure or parent_closure, None
        intervals = limited
    return intervals, closure, special


def _day_label(start: date, end: date) -> str:
    first = f"{WEEKDAYS[start.weekday()]} {start:%d.%m.}"
    return first if start == end else f"{first}–{WEEKDAYS[end.weekday()]} {end:%d.%m.}"


def upcoming_exceptions(shop: dict[str, Any], today: date, domain: dict[str, Any], days: int = 8) -> list[dict[str, Any]]:
    """List deviations from the regular week, merging identical consecutive days."""
    if shop.get("status_override"):
        return []
    result: list[dict[str, Any]] = []
    parent = _parent(shop, domain)
    pending_gap = 0
    for offset in range(days):
        day = today + timedelta(days=offset)
        regular = _regular_intervals(shop, day)
        if parent:
            regular = _intersect(regular, _regular_intervals(parent, day))
        intervals, closure, special = effective_intervals(shop, day, domain)
        if intervals == regular and not special:
            pending_gap += 1
            # Days that are always closed do not interrupt a holiday period.
            if regular:
                pending_gap = days
            continue
        changed = _schedule_facts_on(domain["facts"], shop["id"], day).get("changed_hours")
        reason = (special or closure or changed or {}).get("reason", "")
        hours = " + ".join(f"{start}–{end}" for start, end in intervals) if intervals else "geschlossen"
        text = f"{hours} ({reason})" if reason else hours
        previous = result[-1] if result else None
        if previous and previous["text"] == text and pending_gap < days:
            previous["end"] = day.isoformat()
        else:
            result.append({"start": day.isoformat(), "end": day.isoformat(), "text": text})
        pending_gap = 0
    for item in result:
        item["label"] = f"{_day_label(date.fromisoformat(item['start']), date.fromisoformat(item['end']))} {item['text']}"
    return result


def _intersect(left: list[list[str]], right: list[list[str]]) -> list[list[str]]:
    result = []
    for first in left:
        for second in right:
            start, end = max(first[0], second[0]), min(first[1], second[1])
            if start < end:
                result.append([start, end])
    return result


def _next_opening(shop: dict[str, Any], now: datetime, domain: dict[str, Any]) -> tuple[date, str] | None:
    for offset in range(400):
        day = now.date() + timedelta(days=offset)
        intervals, _, _ = effective_intervals(shop, day, domain)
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
    return f"{WEEKDAYS[day.weekday()]}, {day:%d.%m.}"


def shop_state(shop: dict[str, Any], now: datetime, domain: dict[str, Any]) -> dict[str, Any]:
    """Calculate presentation state without persisting derived prose."""
    if shop.get("status_override"):
        return {"status": shop["status_override"], "statusText": shop["status_text"], "next": shop["next_text"], "availableToday": False}
    intervals, closure, special = effective_intervals(shop, now.date(), domain)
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
        exceptions = upcoming_exceptions(shop, now.date(), domain)
        public["exceptions"] = exceptions
        public["exceptionToday"] = bool(exceptions and exceptions[0]["start"] <= now.date().isoformat())
        public["exceptionText"] = " · ".join(item["label"] for item in exceptions[:3]) or None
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
