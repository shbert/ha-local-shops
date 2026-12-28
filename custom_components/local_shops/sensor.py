"""Native Local Shops sensors."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.entity import EntityCategory
from homeassistant.util import dt as dt_util

from .entity import LocalShopsEntity
from .status import public_shops


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Expose every shop plus integration diagnostics."""
    runtime = hass.data["local_shops"][entry.entry_id]
    shops = runtime["domain"].data()["shops"]
    entities = [LocalShopSensor(entry, runtime, shop["id"]) for shop in shops]
    entities.extend(
        [
            LocalShopsCountSensor(entry, runtime, "open_proposals", "Offene Vorschläge"),
            LocalShopsCountSensor(entry, runtime, "city_events", "Stadtveranstaltungen"),
            LocalShopsLastRefreshSensor(entry, runtime),
        ]
    )
    async_add_entities(entities)


class LocalShopSensor(LocalShopsEntity, SensorEntity):
    """Represent one shop's operational state."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["open", "closed", "special", "observed", "unknown"]
    _attr_icon = "mdi:storefront-outline"

    def __init__(self, entry, runtime, shop_id: str) -> None:
        super().__init__(entry, runtime, f"shop_{shop_id}")
        self._shop_id = shop_id
        shop = next(item for item in runtime["domain"].data()["shops"] if item["id"] == shop_id)
        self._attr_name = shop["name"]

    @property
    def _shop(self):
        return next(item for item in public_shops(self._runtime["domain"].data(), dt_util.now()) if item["id"] == self._shop_id)

    @property
    def native_value(self):
        return self._shop["status"]

    @property
    def extra_state_attributes(self):
        shop = self._shop
        return {
            "status_text": shop.get("statusText"),
            "next_change": shop.get("next"),
            "category": shop.get("category"),
            "address": shop.get("address"),
            "regular_hours": shop.get("hours"),
            "notice": shop.get("notice"),
            "freshness": shop.get("freshness"),
            "source_count": shop.get("sources", 0),
            "exception_today": shop.get("exceptionToday", False),
            "exception_text": shop.get("exceptionText"),
            "exceptions": shop.get("exceptions", []),
        }


class LocalShopsCountSensor(LocalShopsEntity, SensorEntity):
    """Expose a small diagnostic count."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:counter"

    def __init__(self, entry, runtime, kind: str, name: str) -> None:
        super().__init__(entry, runtime, kind)
        self._kind = kind
        self._attr_name = name

    @property
    def native_value(self):
        if self._kind == "city_events":
            domain = self._runtime["domain"].data()
            return len(domain.get("events", [])) + len(domain.get("discovered_events", []))
        return sum(1 for item in self._runtime["inbox"].items() if item.get("status") == "new")


class LocalShopsLastRefreshSensor(LocalShopsEntity, SensorEntity):
    """Expose coordinator health and its last completion time."""

    _attr_name = "Letzter Prüflauf"
    _attr_icon = "mdi:update"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, runtime) -> None:
        super().__init__(entry, runtime, "last_refresh")

    @property
    def native_value(self):
        return self._runtime["coordinator"].last_run

    @property
    def extra_state_attributes(self):
        return self._runtime["coordinator"].last_summary or {}
