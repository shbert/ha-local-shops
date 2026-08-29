"""Read-only iCalendar synchronization for city events."""

from __future__ import annotations

from datetime import datetime
import hashlib
import ipaddress
import socket
from typing import Any
from urllib.parse import urlsplit

MAX_CALENDAR_BYTES = 2 * 1024 * 1024


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return lines


def _value(line: str) -> tuple[str, str]:
    left, _, value = line.partition(":")
    return left.split(";", 1)[0].upper(), value


def _text(value: str) -> str:
    return value.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _date(value: str) -> tuple[str, str | None]:
    raw = value.rstrip("Z")
    if len(raw) == 8:
        return datetime.strptime(raw, "%Y%m%d").date().isoformat(), None
    parsed = datetime.strptime(raw[:15], "%Y%m%dT%H%M%S")
    return parsed.date().isoformat(), parsed.time().isoformat(timespec="minutes")


def parse_icalendar(text: str) -> list[dict[str, Any]]:
    """Parse the event fields needed by the dashboard without dependencies."""
    events: list[dict[str, Any]] = []
    current: dict[str, str] | None = None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT" and current is not None:
            if current.get("DTSTART") and current.get("SUMMARY"):
                start, start_time = _date(current["DTSTART"])
                end, end_time = _date(current.get("DTEND", current["DTSTART"]))
                uid = current.get("UID") or hashlib.sha256(
                    f"{current['SUMMARY']}|{current['DTSTART']}".encode()
                ).hexdigest()
                events.append({
                    "id": f"ics-{hashlib.sha256(uid.encode()).hexdigest()[:20]}",
                    "external_id": uid,
                    "title": _text(current["SUMMARY"]),
                    "start": start,
                    "end": end,
                    "start_time": start_time,
                    "end_time": end_time,
                    "all_day": start_time is None,
                    "end_exclusive": start_time is None and "DTEND" in current,
                    "location": _text(current.get("LOCATION", "")),
                    "description": _text(current.get("DESCRIPTION", "")),
                    "url": current.get("URL", ""),
                    "source": "city_calendar",
                    "status": "confirmed",
                })
            current = None
            continue
        if current is not None and ":" in line:
            key, value = _value(line)
            if key in {"UID", "SUMMARY", "DTSTART", "DTEND", "LOCATION", "DESCRIPTION", "URL"}:
                current[key] = value
    return events


async def fetch_calendar(hass, url: str) -> list[dict[str, Any]]:
    """Fetch a private HTTPS ICS feed while preventing access to local networks."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("calendar URL must be an HTTPS URL")
    addresses = await hass.async_add_executor_job(socket.getaddrinfo, parsed.hostname, 443, 0, socket.SOCK_STREAM)
    if any(ipaddress.ip_address(item[4][0]).is_private or ipaddress.ip_address(item[4][0]).is_loopback or ipaddress.ip_address(item[4][0]).is_link_local for item in addresses):
        raise ValueError("private calendar addresses are not allowed")
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    session = async_get_clientsession(hass)
    async with session.get(url, allow_redirects=False, headers={"User-Agent": "Home Assistant Local Shops/0.1"}) as response:
        if response.status != 200:
            raise ValueError(f"calendar returned HTTP {response.status}")
        payload = await response.content.read(MAX_CALENDAR_BYTES + 1)
        if len(payload) > MAX_CALENDAR_BYTES:
            raise ValueError("calendar is larger than 2 MiB")
    return parse_icalendar(payload.decode(response.charset or "utf-8", "replace"))
