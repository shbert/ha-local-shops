"""Validation for editable shops and calendar facts."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any
from uuid import uuid4

from .public_holidays import REGIONS

FACT_TYPES = {
    "closure", "changed_hours", "special_opening",
    "operational_advisory", "observed_attendance",
}


def _slug(value: str) -> str:
    value = value.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    value = "".join(character for character in unicodedata.normalize("NFKD", value) if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def _schedule(value: Any) -> dict[str, list[list[str]]]:
    if not isinstance(value, dict):
        raise ValueError("schedule must be an object")
    result: dict[str, list[list[str]]] = {}
    for day, intervals in value.items():
        if day not in {str(number) for number in range(1, 8)} or not isinstance(intervals, list):
            raise ValueError("invalid schedule day")
        clean = []
        for interval in intervals:
            if not isinstance(interval, list) or len(interval) != 2:
                raise ValueError("invalid schedule interval")
            try:
                start = datetime.strptime(interval[0], "%H:%M").strftime("%H:%M")
                end = datetime.strptime(interval[1], "%H:%M").strftime("%H:%M")
            except (TypeError, ValueError) as err:
                raise ValueError("schedule times must be HH:MM") from err
            if start >= end:
                raise ValueError("schedule start must be before end")
            clean.append([start, end])
        if clean:
            result[day] = clean
    return result


def normalize_shop(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a persisted shop from form or AI-proposed fields."""
    name = str(payload.get("name", existing.get("name", "") if existing else "")).strip()
    if not name:
        raise ValueError("name is required")
    item = dict(existing or {})
    item.update({
        "id": existing["id"] if existing else (_slug(str(payload.get("id") or name)) or uuid4().hex),
        "name": name[:120],
        "category": str(payload.get("category", item.get("category", "Einzelhandel"))).strip()[:80],
        "icon": str(payload.get("icon", item.get("icon", "🏪"))).strip()[:8] or "🏪",
        "address": str(payload.get("address", item.get("address", ""))).strip()[:200],
        "hours": str(payload.get("hours", item.get("hours", ""))).strip()[:300],
        "notice": str(payload.get("notice", item.get("notice", "Keine aktuelle Meldung"))).strip()[:500],
        "freshness": str(payload.get("freshness", item.get("freshness", "Heute"))).strip()[:40],
    })
    if "holiday_region" in payload:
        region = str(payload["holiday_region"] or "").strip()
        if region and region not in REGIONS:
            raise ValueError("unknown holiday region")
        item["holiday_region"] = region
    if "schedule" in payload:
        item["schedule"] = _schedule(payload["schedule"])
        item.pop("schedule_kind", None)
    return item


def normalize_fact(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a manually entered calendar fact."""
    kind = payload.get("type", existing.get("type") if existing else None)
    if kind not in FACT_TYPES:
        raise ValueError("unsupported fact type")
    shop_id = str(payload.get("shop_id", existing.get("shop_id", "") if existing else "")).strip()
    if not shop_id:
        raise ValueError("shop_id is required")
    start = str(payload.get("start", existing.get("start", "") if existing else ""))
    end = str(payload.get("end", existing.get("end", start) if existing else start))
    try:
        start = datetime.strptime(start, "%Y-%m-%d").date().isoformat()
        end = datetime.strptime(end, "%Y-%m-%d").date().isoformat()
    except ValueError as err:
        raise ValueError("dates must be YYYY-MM-DD") from err
    if end < start:
        raise ValueError("end must not be before start")
    item = dict(existing or {})
    item.update({"id": existing["id"] if existing else uuid4().hex, "shop_id": shop_id, "type": kind, "start": start, "end": end, "reason": str(payload.get("reason", item.get("reason", ""))).strip()[:500], "status": "active", "provenance": item.get("provenance", "manual_entry"), "confidence": item.get("confidence", "confirmed_by_user")})
    if payload.get("source_url"):
        item["source_url"] = str(payload["source_url"])[:1000]
        item["provenance"] = "verified_web_source"
    intervals = payload.get("intervals")
    if intervals:
        item["intervals"] = _schedule({"1": intervals})["1"]
    elif kind in {"special_opening", "changed_hours"}:
        raise ValueError("hours are required for this fact type")
    else:
        item.pop("intervals", None)
    return item
