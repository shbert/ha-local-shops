"""Manual refresh button."""

from homeassistant.components.button import ButtonEntity

from .entity import LocalShopsEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Add the source refresh button."""
    async_add_entities([LocalShopsRefreshButton(entry, hass.data["local_shops"][entry.entry_id])])


class LocalShopsRefreshButton(LocalShopsEntity, ButtonEntity):
    """Run the same coordinator path as the schedule and panel."""

    _attr_name = "Quellen jetzt prüfen"
    _attr_icon = "mdi:web-sync"

    def __init__(self, entry, runtime) -> None:
        super().__init__(entry, runtime, "refresh_sources")

    async def async_press(self) -> None:
        await self._runtime["coordinator"].async_refresh_all()
