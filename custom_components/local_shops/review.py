"""Validation and normalization for inbox review actions."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4


FACT_TYPES = {
    "closure",
    "changed_hours",
    "special_opening",
    "operational_advisory",
    "observed_attendance",
}


def _date(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} is required")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as err:
        raise ValueError(f"{field} must be YYYY-MM-DD") from err


def _intervals(value: Any) -> list[list[str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("intervals must be a list")
    result = []
    for interval in value:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("each interval needs a start and end")
        try:
            start = datetime.strptime(interval[0], "%H:%M").strftime("%H:%M")
            end = datetime.strptime(interval[1], "%H:%M").strftime("%H:%M")
        except (TypeError, ValueError) as err:
            raise ValueError("interval times must be HH:MM") from err
        if start >= end:
            raise ValueError("interval start must be before end")
        result.append([start, end])
    return result


def build_fact(
    domain: dict[str, Any],
    inbox_item: dict[str, Any],
    payload: dict[str, Any],
    observed_at: datetime,
) -> dict[str, Any]:
    """Validate review input and build an active, evidence-linked fact."""
    kind = payload.get("type")
    if kind not in FACT_TYPES:
        raise ValueError("unsupported fact type")
    shop_ref = payload.get("shop_id") or inbox_item.get("shop")
    shop = next(
        (
            item
            for item in domain["shops"]
            if item["id"] == shop_ref or item["name"] == shop_ref
        ),
        None,
    )
    if shop is None:
        raise ValueError("select a known shop")
    start = _date(payload.get("start"), "start")
    end = _date(payload.get("end", start), "end")
    if end < start:
        raise ValueError("end must not be before start")
    reason = str(payload.get("reason") or inbox_item.get("note") or "Foto-Hinweis").strip()
    if not reason:
        raise ValueError("reason is required")
    intervals = _intervals(payload.get("intervals"))
    if kind in {"special_opening", "changed_hours"} and not intervals:
        raise ValueError("changed hours and special openings need intervals")
    fact = {
        "id": uuid4().hex,
        "shop_id": shop["id"],
        "type": kind,
        "start": start,
        "end": end,
        "reason": reason[:500],
        "status": "active",
        "confidence": "confirmed_by_user",
        "provenance": "user_upload",
        "observed_at": observed_at.isoformat(),
        "evidence": {"inbox_item_id": inbox_item["id"], **{key: inbox_item[key] for key in ("sha256", "image_url", "source_url") if inbox_item.get(key)}},
    }
    if intervals:
        fact["intervals"] = intervals
    return fact
