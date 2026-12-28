"""Durable inbox storage for Local Shops."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    DOMAIN_STORAGE_KEY,
    DOMAIN_STORAGE_VERSION,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .domain import empty_domain
from .profile import merge_profile


class InboxStore:
    """Persist uploaded shop notices."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, STORAGE_KEY, private=True
        )
        self._items: list[dict[str, Any]] = []

    async def async_load(self) -> None:
        """Load inbox records."""
        data = await self._store.async_load() or {}
        self._items = data.get("items", [])

    def items(self) -> list[dict[str, Any]]:
        """Return newest records first."""
        return list(reversed(self._items))

    def get(self, item_id: str) -> dict[str, Any] | None:
        """Return one record."""
        return next((item for item in self._items if item["id"] == item_id), None)

    async def async_add(self, item: dict[str, Any]) -> None:
        """Add a record."""
        self._items.append(item)
        await self._async_save()

    async def async_delete(self, item_id: str) -> dict[str, Any] | None:
        """Delete and return a record."""
        item = self.get(item_id)
        if item is None:
            return None
        self._items.remove(item)
        await self._async_save()
        return item

    async def async_update(self, item_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        """Update and return an inbox record."""
        item = self.get(item_id)
        if item is None:
            return None
        item.update(changes)
        await self._async_save()
        return item

    async def _async_save(self) -> None:
        await self._store.async_save({"items": self._items})


class DomainStore:
    """Persist normalized shops, facts, relationships, and sources."""

    def __init__(self, hass: HomeAssistant, city_name: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, DOMAIN_STORAGE_VERSION, DOMAIN_STORAGE_KEY, private=True
        )
        self._data: dict[str, Any] = {}
        self._city_name = city_name

    async def async_load(self) -> None:
        """Load the domain, starting new installations with an empty profile."""
        stored = await self._store.async_load()
        if stored is None:
            self._data = empty_domain(self._city_name)
            await self._store.async_save(self._data)
            return
        self._data = stored
        changed = False
        for key, default in (("city_name", self._city_name), ("events", []), ("discovered_events", [])):
            if key not in self._data:
                self._data[key] = default
                changed = True
        if changed:
            await self._store.async_save(self._data)

    def data(self) -> dict[str, Any]:
        """Return the normalized domain document."""
        return self._data

    def set_holiday_region(self, region: str | None) -> None:
        """Apply the configured public-holiday region to status calculation."""
        self._data["holiday_region"] = region or None

    async def async_add_fact(self, fact: dict[str, Any]) -> None:
        """Persist a normalized fact."""
        self._data["facts"].append(fact)
        await self._store.async_save(self._data)

    async def async_save_shop(self, shop: dict[str, Any]) -> None:
        """Create or replace a shop."""
        existing = next((item for item in self._data["shops"] if item["id"] == shop["id"]), None)
        if existing is None:
            self._data["shops"].append(shop)
        else:
            self._data["shops"][self._data["shops"].index(existing)] = shop
        await self._store.async_save(self._data)

    async def async_save_fact(self, fact: dict[str, Any]) -> None:
        """Create or replace a fact."""
        existing = next((item for item in self._data["facts"] if item["id"] == fact["id"]), None)
        if existing is None:
            self._data["facts"].append(fact)
        else:
            self._data["facts"][self._data["facts"].index(existing)] = fact
        await self._store.async_save(self._data)

    async def async_replace_events(self, events: list[dict[str, Any]]) -> None:
        """Replace externally synchronized city events atomically."""
        self._data["events"] = events
        await self._store.async_save(self._data)

    async def async_import_profile(self, profile: dict[str, Any]) -> None:
        """Merge a validated portable city profile."""
        self._data = merge_profile(self._data, profile)
        await self._store.async_save(self._data)

    async def async_save_discovered_events(self, events: list[dict[str, Any]]) -> None:
        """Merge explicitly reviewed city events by stable ID."""
        existing = {item["id"]: item for item in self._data["discovered_events"]}
        existing.update({item["id"]: item for item in events})
        self._data["discovered_events"] = list(existing.values())
        await self._store.async_save(self._data)

    async def async_delete_discovered_event(self, event_id: str) -> bool:
        """Remove one previously reviewed web discovery."""
        event = next((item for item in self._data["discovered_events"] if item["id"] == event_id), None)
        if event is None:
            return False
        self._data["discovered_events"].remove(event)
        await self._store.async_save(self._data)
        return True

    async def async_delete_source(self, source_id: str) -> bool:
        """Delete a configured source definition."""
        source = next((item for item in self._data["sources"] if item["id"] == source_id), None)
        if source is None:
            return False
        self._data["sources"].remove(source)
        await self._store.async_save(self._data)
        return True

    async def async_save_source(self, source: dict[str, Any]) -> None:
        """Create or replace a shop or city source."""
        existing = next(
            (
                item
                for item in self._data["sources"]
                if item.get("id") == source.get("id")
                or (
                    item.get("url") == source.get("url")
                    and item.get("shop_id") == source.get("shop_id")
                    and item.get("scope") == source.get("scope")
                )
            ),
            None,
        )
        if existing:
            existing.update(source)
        else:
            self._data["sources"].append(source)
        await self._store.async_save(self._data)

    async def async_update_source(self, source_id: str, changes: dict[str, Any]) -> None:
        """Update source refresh metadata."""
        source = next((item for item in self._data["sources"] if item["id"] == source_id), None)
        if source is None:
            return
        source.update(changes)
        await self._store.async_save(self._data)

    async def async_save_relationship(self, relationship: dict[str, Any]) -> None:
        """Create or replace one shop dependency."""
        existing = next((item for item in self._data["relationships"] if item.get("shop_id") == relationship["shop_id"] and item.get("type") == relationship["type"]), None)
        if existing:
            existing.update(relationship)
        else:
            self._data["relationships"].append(relationship)
        await self._store.async_save(self._data)

    async def async_delete_relationship(self, relationship_id: str) -> bool:
        """Delete a dependency by its stable public ID."""
        existing = next((item for item in self._data["relationships"] if item.get("id") == relationship_id or f"{item.get('type')}:{item.get('shop_id')}:{item.get('parent_id')}" == relationship_id), None)
        if existing is None:
            return False
        self._data["relationships"].remove(existing)
        await self._store.async_save(self._data)
        return True

    async def async_delete_fact(self, fact_id: str) -> dict[str, Any] | None:
        """Delete and return a fact, used by the review undo action."""
        fact = next(
            (item for item in self._data["facts"] if item["id"] == fact_id), None
        )
        if fact is None:
            return None
        self._data["facts"].remove(fact)
        await self._store.async_save(self._data)
        return fact
