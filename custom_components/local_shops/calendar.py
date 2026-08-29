"""Native read-only calendar for city and shop events."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.util import dt as dt_util

from .entity import LocalShopsEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Add one combined city information calendar."""
    async_add_entities([LocalShopsCalendar(entry, hass.data["local_shops"][entry.entry_id])])


class LocalShopsCalendar(LocalShopsEntity, CalendarEntity):
    """Expose synchronized and locally reviewed events to HA automations."""

    _attr_name = "Termine"
    _attr_icon = "mdi:calendar-city"
    _attr_initial_color = "#16734b"

    def __init__(self, entry, runtime) -> None:
        super().__init__(entry, runtime, "calendar")

    def _events(self) -> list[CalendarEvent]:
        domain = self._runtime["domain"].data()
        shops = {item["id"]: item["name"] for item in domain["shops"]}
        result: list[CalendarEvent] = []
        for item in [*domain.get("events", []), *domain.get("discovered_events", [])]:
            start, end = _calendar_range(item)
            result.append(
                CalendarEvent(
                    start=start,
                    end=end,
                    summary=item["title"],
                    description=item.get("description") or None,
                    location=item.get("location") or None,
                    uid=item.get("external_id") or item["id"],
                )
            )
        for fact in domain.get("facts", []):
            if fact.get("status") != "active":
                continue
            start = date.fromisoformat(fact["start"])
            end = date.fromisoformat(fact["end"]) + timedelta(days=1)
            result.append(
                CalendarEvent(
                    start=start,
                    end=end,
                    summary=f"{shops.get(fact['shop_id'], fact['shop_id'])}: {fact.get('reason', fact['type'])}",
                    description=f"Local Shops · {fact['type']}",
                    uid=fact["id"],
                )
            )
        return sorted(result, key=lambda event: _sort_value(event.start))

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        return next((event for event in self._events() if _sort_value(event.end) > now), None)

    async def async_get_events(self, hass, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        return [
            event for event in self._events()
            if _sort_value(event.end) > start_date and _sort_value(event.start) < end_date
        ]


def _calendar_range(item) -> tuple[date | datetime, date | datetime]:
    start_date = date.fromisoformat(item["start"])
    end_date = date.fromisoformat(item.get("end", item["start"]))
    if item.get("all_day", not item.get("start_time")):
        if item.get("end_exclusive") and end_date > start_date:
            return start_date, end_date
        return start_date, end_date + timedelta(days=1)
    tz = dt_util.DEFAULT_TIME_ZONE
    start = datetime.combine(start_date, time.fromisoformat(item["start_time"]), tzinfo=tz)
    end = datetime.combine(end_date, time.fromisoformat(item.get("end_time") or item["start_time"]), tzinfo=tz)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def _sort_value(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min, tzinfo=dt_util.DEFAULT_TIME_ZONE)
