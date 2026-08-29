"""Portable city profile structure for the Local Shops domain store."""

from __future__ import annotations

from typing import Any


def empty_domain(city_name: str) -> dict[str, Any]:
    """Return an empty, portable city profile for a new installation."""
    return {"city_name": city_name, "shops": [], "facts": [], "events": [], "discovered_events": [], "relationships": [], "sources": []}
