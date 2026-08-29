"""Shared native entity helpers."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN


class LocalShopsEntity(Entity):
    """Base entity for the city information service."""

    _attr_has_entity_name = True

    def __init__(self, entry, runtime, unique_suffix: str) -> None:
        self._entry = entry
        self._runtime = runtime
        self._attr_unique_id = f"{entry.entry_id}_{unique_suffix}"
        city = runtime["domain"].data().get("city_name", entry.title)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Local Shops {city}",
            manufacturer="Local Shops",
            model="City information service",
        )

    async def async_added_to_hass(self) -> None:
        """Update state after every source refresh."""
        self.async_on_remove(
            self._runtime["coordinator"].add_listener(self.async_write_ha_state)
        )
