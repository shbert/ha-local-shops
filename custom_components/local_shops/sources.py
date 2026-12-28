"""Safe first-party webpage verification and structured-data extraction."""

from __future__ import annotations

import ipaddress
import json
import socket
import hashlib
import re
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

MAX_SOURCE_BYTES = 2 * 1024 * 1024
DAY_NUMBERS = {"Monday": "1", "Tuesday": "2", "Wednesday": "3", "Thursday": "4", "Friday": "5", "Saturday": "6", "Sunday": "7"}
MONTH_NUMBERS = {name.casefold(): index for index, name in enumerate(("", "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")) if name}


class _StructuredDataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.documents: list[Any] = []
        self._json_ld = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "script" and values.get("type") == "application/ld+json":
            self._json_ld = True
            self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._json_ld:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._json_ld:
            try:
                value = json.loads("".join(self._chunks))
                self.documents.extend(value if isinstance(value, list) else [value])
            except (json.JSONDecodeError, TypeError):
                pass
            self._json_ld = False


class _RelevantTextParser(HTMLParser):
    """Extract human-facing event-like blocks without navigation or scripts."""

    CONTENT_TAGS = {"article", "h1", "h2", "h3", "h4", "li", "p", "time"}
    IGNORE_TAGS = {"script", "style", "nav", "footer", "header", "form", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__()
        self._ignored = 0
        self._content = 0
        self._chunks: list[str] = []
        self.lines: list[str] = []
        self.script_sources: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and (source := dict(attrs).get("src")):
            self.script_sources.append(source)
        if tag in self.IGNORE_TAGS:
            self._ignored += 1
        elif not self._ignored and tag in self.CONTENT_TAGS:
            self._content += 1
            self._chunks = []

    def handle_data(self, data: str) -> None:
        if not self._ignored and self._content:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.IGNORE_TAGS and self._ignored:
            self._ignored -= 1
        elif not self._ignored and tag in self.CONTENT_TAGS and self._content:
            text = re.sub(r"\s+", " ", " ".join(self._chunks)).strip()
            if len(text) >= 3 and text not in self.lines:
                self.lines.append(text)
            self._content -= 1
            self._chunks = []


def extract_business(html: str) -> dict[str, Any] | None:
    """Extract a reviewable shop proposal from Schema.org JSON-LD."""
    parser = _StructuredDataParser()
    parser.feed(html)
    business = next((item for item in parser.documents if isinstance(item, dict) and item.get("@type") in {"LocalBusiness", "Store", "CafeOrCoffeeShop"}), None)
    if business is None:
        return None
    schedule: dict[str, list[list[str]]] = {}
    for spec in business.get("openingHoursSpecification", []):
        opens, closes = spec.get("opens"), spec.get("closes")
        if not opens or not closes or opens == "null" or closes == "null":
            continue
        days = spec.get("dayOfWeek", [])
        if isinstance(days, str):
            days = [days]
        for day in days:
            day = str(day).rsplit("/", 1)[-1]
            if day in DAY_NUMBERS:
                schedule[DAY_NUMBERS[day]] = [[opens[:5], closes[:5]]]
    address = business.get("address", {})
    groups: list[str] = []
    labels = {"1": "Mo", "2": "Di", "3": "Mi", "4": "Do", "5": "Fr", "6": "Sa", "7": "So"}
    for day, intervals in schedule.items():
        groups.append(f"{labels[day]} " + ", ".join(f"{start}–{end}" for start, end in intervals))
    return {
        "name": business.get("name", ""),
        "address": ", ".join(filter(None, [address.get("streetAddress"), address.get("postalCode"), address.get("addressLocality")])),
        "schedule": schedule,
        "hours": " · ".join(groups),
        "telephone": business.get("telephone", ""),
    }


def extract_events(html: str) -> list[dict[str, Any]]:
    """Extract reviewable Schema.org Event records from JSON-LD."""
    parser = _StructuredDataParser()
    parser.feed(html)
    candidates: list[dict[str, Any]] = []
    for document in parser.documents:
        candidates.extend(_event_documents(document))
    result: list[dict[str, Any]] = []
    for event in candidates:
        title = str(event.get("name", "")).strip()
        start = _iso_date(event.get("startDate"))
        if not title or not start:
            continue
        end = _iso_date(event.get("endDate")) or start
        location = event.get("location", {})
        if isinstance(location, dict):
            address = location.get("address", {})
            if isinstance(address, dict):
                address = ", ".join(filter(None, [address.get("streetAddress"), address.get("addressLocality")]))
            location = address or location.get("name", "")
        raw_id = str(event.get("@id") or event.get("url") or f"{title}|{start}|{location}")
        result.append({
            "id": f"web-{hashlib.sha256(raw_id.encode()).hexdigest()[:20]}",
            "external_id": raw_id,
            "title": title,
            "start": start,
            "end": end,
            "all_day": "T" not in str(event.get("startDate", "")),
            "end_exclusive": False,
            "start_time": _iso_time(event.get("startDate")),
            "end_time": _iso_time(event.get("endDate")),
            "location": str(location or ""),
            "description": str(event.get("description", ""))[:1000],
            "url": str(event.get("url", "")),
            "source": "city_source",
            "status": "proposed",
        })
    return result


def extract_relevant_text(html: str, limit: int = 20_000) -> str:
    """Return stable, compact visible blocks suitable for change detection."""
    parser = _RelevantTextParser()
    parser.feed(html)
    return "\n".join(parser.lines)[:limit]


def extract_script_text(script: str, limit: int = 30_000) -> str:
    """Extract likely human prose from a minified application bundle."""
    candidates: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    pattern = re.compile(r'"((?:\\.|[^"\\]){0,1200})"|`((?:\\.|[^`\\]){0,1200})`')
    for match in pattern.finditer(script):
        value = match.group(1) if match.group(1) is not None else match.group(2)
        value = value.replace("\\n", " ").replace("\\t", " ").replace('\\"', '"')
        value = re.sub(r"<[^>]+>|\s+", " ", value).strip()
        words = re.findall(r"[A-Za-zÀ-ž]{2,}", value)
        if len(words) < 4 or value.startswith(("http://", "https://")):
            continue
        if not re.search(r"[.!?]|\b\d{1,2}[./-]\d{1,2}|\b(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b", value, re.I):
            continue
        if value in seen:
            continue
        seen.add(value)
        score = 0
        if re.search(r"\b\d{1,2}[./-]\d{1,2}|\b\d{4}\b", value):
            score += 8
        if re.search(r"\b(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b", value, re.I):
            score += 8
        if re.search(r"event|termin|fest|konzert|markt|sperr|geschlossen|öffnung|verkehr", value, re.I):
            score += 5
        if len(value) <= 500:
            score += 2
        candidates.append((score, match.start(), value))
    priority: list[tuple[int, int, str]] = []
    short_pattern = re.compile(r'"((?:\\.|[^"\\]){0,500})"|`((?:\\.|[^`\\]){0,500})`')
    for match in re.finditer(r"sperr|veranstalt|event|termin|fest|öffnung|geschlossen|verkehr", script, re.I):
        window = script[max(0, match.start() - 700):min(len(script), match.end() + 1200)]
        values = []
        for literal in short_pattern.finditer(window):
            value = (literal.group(1) if literal.group(1) is not None else literal.group(2)).replace("\\n", " ").replace('\\"', '"')
            value = re.sub(r"<[^>]+>|\s+", " ", value).strip()
            if (re.search(r"[A-Za-zÀ-ž]", value) or re.search(r"\d{1,2}[./-]\d{1,2}|\b20\d{2}\b", value)) and not value.startswith(("http://", "https://")):
                values.append(value)
        combined = re.sub(r"\s+", " ", " ".join(values)).strip()
        if len(combined) < 40 or not re.search(r"\d{1,2}[./-]\d{1,2}|\b20\d{2}\b|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember", combined, re.I):
            continue
        score = len(re.findall(r"sperr|veranstalt|event|termin|fest|öffnung|geschlossen|verkehr", combined, re.I))
        if not any(item[2] == combined for item in priority):
            priority.append((score, match.start(), combined))
    ordered = [item[2] for item in sorted(candidates, key=lambda item: (-item[0], item[1]))]
    prioritized = [item[2] for item in sorted(priority, key=lambda item: (-item[0], item[1]))]
    return "\n".join([*prioritized, *ordered])[:limit]


def extract_dated_notices(text: str, today: date) -> list[dict[str, Any]]:
    """Extract common explicit German event and closure formulations."""
    cleaned = re.sub(r"\b(?:strong|normal|important|section|div|span|p|h\d)\b", " ", text, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned)
    result: list[dict[str, Any]] = []
    event_pattern = re.compile(
        r"(?P<title>[A-ZÄÖÜ][A-Za-zÀ-ž0-9 .&'’-]{2,80}?)\s+(?:findet\s+)?vom\s+(?P<start>\d{1,2})\.\s+bis\s+(?P<end>\d{1,2})\.\s+(?P<month>[A-Za-zÄÖÜäöü]+)\s+(?P<year>20\d{2})\s+statt",
        re.I,
    )
    for match in event_pattern.finditer(cleaned):
        month = MONTH_NUMBERS.get(match.group("month").casefold())
        if not month:
            continue
        start = date(int(match.group("year")), month, int(match.group("start")))
        end = date(int(match.group("year")), month, int(match.group("end")))
        title = match.group("title").strip(" .:-")[-120:]
        result.append(_dated_item(title, start, end, "event", text))
    closure_pattern = re.compile(
        r"Ab\s+(?P<start>\d{1,2})\.(?P<month>\d{1,2})\.?\s+(?:ist\s+(?:das|der|die)\s+)?(?P<title>[A-ZÄÖÜ][A-Za-zÀ-ž0-9 .&'’-]{2,80}?)\s+gesperrt.*?Ende\s+(?P<endmonth>[A-Za-zÄÖÜäöü]+)",
        re.I,
    )
    for match in closure_pattern.finditer(cleaned):
        end_month = MONTH_NUMBERS.get(match.group("endmonth").casefold())
        if not end_month:
            continue
        start_month = int(match.group("month"))
        year = today.year if start_month <= end_month else today.year - 1
        start = date(year, start_month, int(match.group("start")))
        next_month = date(year + (end_month == 12), end_month % 12 + 1, 1)
        end = date.fromordinal(next_month.toordinal() - 1)
        result.append(_dated_item(f"Sperrung {match.group('title').strip()}", start, end, "advisory", text))
    unique = {item["id"]: item for item in result}
    return list(unique.values())


def _dated_item(title: str, start: date, end: date, kind: str, description: str) -> dict[str, Any]:
    external_id = f"detected|{title}|{start.isoformat()}"
    return {
        "id": f"web-{hashlib.sha256(external_id.encode()).hexdigest()[:20]}", "external_id": external_id,
        "title": title, "start": start.isoformat(), "end": end.isoformat(), "all_day": True,
        "end_exclusive": False, "start_time": None, "end_time": None, "location": "",
        "description": description[:1000], "url": "", "source": "city_source_deterministic",
        "kind": kind, "status": "proposed",
    }


async def fetch_relevant_source_text(hass, url: str) -> str:
    """Fetch HTML plus a bounded same-origin module bundle for SPA content."""
    html, _ = await fetch_source(hass, url)
    parser = _RelevantTextParser()
    parser.feed(html)
    parts = ["\n".join(parser.lines)]
    origin = urlsplit(url)
    for source in parser.script_sources[:3]:
        script_url = urljoin(url, source)
        parsed = urlsplit(script_url)
        if parsed.scheme != "https" or parsed.hostname != origin.hostname:
            continue
        script, _ = await fetch_source(hass, script_url)
        if prose := extract_script_text(script):
            parts.append(prose)
    return "\n".join(filter(None, parts))[:40_000]


def _event_documents(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for value_item in value for item in _event_documents(value_item)]
    if not isinstance(value, dict):
        return []
    result = [value] if str(value.get("@type", "")).rsplit("/", 1)[-1] == "Event" else []
    for key in ("@graph", "itemListElement"):
        result.extend(_event_documents(value.get(key)))
    return result


def _iso_date(value: Any) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def _iso_time(value: Any) -> str | None:
    text = str(value or "")
    if "T" not in text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).time().isoformat(timespec="minutes")
    except ValueError:
        return None


def normalized_snapshot(proposal: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Return comparable fields and their stable fingerprint."""
    snapshot = {key: proposal[key] for key in ("address", "hours", "schedule") if proposal.get(key)}
    digest = hashlib.sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return snapshot, digest


class SourceBlocked(ValueError):
    """The site declines automated requests (HTTP 403 or 429)."""

    def __init__(self, status: int, retry_after: str | None = None) -> None:
        super().__init__(f"source returned HTTP {status}")
        self.retry_after = int(retry_after) if retry_after and retry_after.isdigit() else 0


def pause_after_block(source: dict[str, Any], now: datetime, retry_after: int = 0) -> dict[str, Any]:
    """Return source changes that respect a refusal: one day, doubling up to two weeks."""
    count = int(source.get("blocked_count") or 0) + 1
    pause = max(timedelta(days=min(2 ** (count - 1), 14)), timedelta(seconds=min(retry_after, 30 * 86400)))
    return {"blocked_count": count, "declines_bots": True, "next_check": (now + pause).isoformat()}


def pause_after_success(source: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Return source changes after an answer; sites that ever declined stay at one request a day."""
    if not source.get("declines_bots"):
        return {}
    return {"blocked_count": 0, "next_check": (now + timedelta(hours=23)).isoformat()}


def is_paused(source: dict[str, Any], now: datetime) -> bool:
    """Return whether a source must not be requested yet."""
    return bool(source.get("next_check")) and now < datetime.fromisoformat(source["next_check"])


async def fetch_source(hass, url: str) -> tuple[str, dict[str, Any] | None]:
    """Fetch one public HTTPS page; only same-site redirects, never LAN hosts."""
    for _ in range(4):
        text, location = await _fetch_once(hass, url)
        if location is None:
            return text, extract_business(text)
        target = urljoin(url, location)
        if _site(target) != _site(url):
            raise ValueError("source redirects to another site")
        url = target
    raise ValueError("source redirects too often")


def _site(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


async def _fetch_once(hass, url: str) -> tuple[str, str | None]:
    """Return the body, or the redirect target of a single validated request."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("source URL must be a public HTTPS URL")
    addresses = await hass.async_add_executor_job(socket.getaddrinfo, parsed.hostname, 443, 0, socket.SOCK_STREAM)
    if any(ipaddress.ip_address(item[4][0]).is_private or ipaddress.ip_address(item[4][0]).is_loopback or ipaddress.ip_address(item[4][0]).is_link_local for item in addresses):
        raise ValueError("private source addresses are not allowed")
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    session = async_get_clientsession(hass)
    async with session.get(url, allow_redirects=False, headers={"User-Agent": "Home Assistant Local Shops/0.1"}) as response:
        if response.status in {301, 302, 303, 307, 308} and response.headers.get("Location"):
            return "", response.headers["Location"]
        if response.status in {403, 429}:
            raise SourceBlocked(response.status, response.headers.get("Retry-After"))
        if response.status != 200:
            raise ValueError(f"source returned HTTP {response.status}")
        chunks, size = [], 0
        async for chunk in response.content.iter_chunked(65536):
            size += len(chunk)
            if size > MAX_SOURCE_BYTES:
                raise ValueError("source page is larger than 2 MiB")
            chunks.append(chunk)
        text = b"".join(chunks).decode(response.charset or "utf-8", "replace")
    return text, None
