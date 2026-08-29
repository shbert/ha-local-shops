"""Portable, versioned city-profile import and export."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

PROFILE_VERSION = 1
COLLECTIONS = ("shops", "facts", "relationships", "sources", "discovered_events")


def export_profile(domain: dict[str, Any]) -> dict[str, Any]:
    """Export durable city configuration without transient calendar events."""
    return {
        "format": "local_shops_city_profile",
        "version": PROFILE_VERSION,
        "city_name": domain.get("city_name", ""),
        **{
            key: [
                {**deepcopy(item), "id": _item_id(key, item)}
                for item in domain.get(key, [])
            ]
            for key in COLLECTIONS
        },
    }


def validate_profile(value: Any) -> dict[str, Any]:
    """Validate the portable envelope and referential integrity."""
    if not isinstance(value, dict) or value.get("format") != "local_shops_city_profile":
        raise ValueError("not a Local Shops city profile")
    if value.get("version") != PROFILE_VERSION:
        raise ValueError(f"unsupported city profile version: {value.get('version')}")
    city_name = str(value.get("city_name", "")).strip()
    if not city_name:
        raise ValueError("city_name is required")
    result = {"format": value["format"], "version": PROFILE_VERSION, "city_name": city_name}
    for key in COLLECTIONS:
        items = value.get(key, [])
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise ValueError(f"{key} must be a list of objects")
        ids = [_item_id(key, item) for item in items]
        if any(not item_id for item_id in ids) or len(ids) != len(set(ids)):
            raise ValueError(f"{key} contains missing or duplicate ids")
        result[key] = deepcopy(items)
    shop_ids = {item["id"] for item in result["shops"]}
    if any(item.get("shop_id") not in shop_ids for item in result["facts"]):
        raise ValueError("fact references an unknown shop")
    for relationship in result["relationships"]:
        if relationship.get("shop_id") not in shop_ids or relationship.get("parent_id") not in shop_ids:
            raise ValueError("relationship references an unknown shop")
    if any(source.get("shop_id") and source.get("shop_id") not in shop_ids for source in result["sources"]):
        raise ValueError("source references an unknown shop")
    return result


def profile_summary(profile: dict[str, Any]) -> dict[str, Any]:
    """Return a safe preview for an explicit import confirmation."""
    return {
        "city_name": profile["city_name"],
        **{key: len(profile[key]) for key in COLLECTIONS},
    }


def merge_profile(current: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Merge by stable IDs, preserving synchronized city events."""
    result = deepcopy(current)
    if not result.get("shops"):
        result["city_name"] = profile["city_name"]
    for key in COLLECTIONS:
        existing = {_item_id(key, item): item for item in result.get(key, [])}
        existing.update({_item_id(key, item): deepcopy(item) for item in profile[key]})
        result[key] = list(existing.values())
    return result


def _item_id(collection: str, item: dict[str, Any]) -> str:
    if collection == "relationships":
        return str(item.get("id") or f"{item.get('type', '')}:{item.get('shop_id', '')}:{item.get('parent_id', '')}").strip(":")
    return str(item.get("id", "")).strip()
