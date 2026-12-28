"""Local Shops integration setup and config-entry lifecycle."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.http import StaticPathConfig
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_CALENDAR_URL,
    CONF_CITY_NAME,
    CONF_HOLIDAY_REGION,
    CONF_REFRESH_HOURS,
    DEFAULT_REFRESH_HOURS,
    DEFAULT_CITY_NAME,
    DOMAIN,
    MAX_REFRESH_HOURS,
    MIN_REFRESH_HOURS,
    PLATFORMS,
    PANEL_MODULE_URL,
    PANEL_URL_PATH,
    UPLOAD_DIRECTORY,
)
from .coordinator import SourceRefreshCoordinator
from .http import register_views
from .store import DomainStore, InboxStore

CONFIG_SCHEMA = vol.Schema(
    {
        vol.Optional(DOMAIN, default={}): vol.Schema(
            {
                vol.Optional(CONF_CALENDAR_URL): vol.Url(),
                vol.Optional(CONF_REFRESH_HOURS, default=DEFAULT_REFRESH_HOURS): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_REFRESH_HOURS, max=MAX_REFRESH_HOURS),
                ),
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Import legacy YAML once; all runtime setup belongs to the config entry."""
    hass.data.setdefault(DOMAIN, {})
    if DOMAIN in config and not hass.config_entries.async_entries(DOMAIN):
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": "import"},
                data=dict(config.get(DOMAIN) or {}),
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Local Shops from a UI-managed config entry."""
    if CONF_CITY_NAME not in entry.data:
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_CITY_NAME: DEFAULT_CITY_NAME},
            title=DEFAULT_CITY_NAME,
        )
    upload_dir = Path(hass.config.path(".storage", UPLOAD_DIRECTORY))
    await hass.async_add_executor_job(upload_dir.mkdir, 0o750, True, True)

    options = {**entry.data, **entry.options}
    runtime = hass.data[DOMAIN].get("shared")
    if runtime is None:
        inbox_store = InboxStore(hass)
        domain_store = DomainStore(hass, options.get(CONF_CITY_NAME, entry.title))
        await inbox_store.async_load()
        await domain_store.async_load()
        coordinator = SourceRefreshCoordinator(hass, domain_store, inbox_store)
        runtime = {
            "inbox": inbox_store,
            "domain": domain_store,
            "coordinator": coordinator,
        }
        hass.data[DOMAIN]["shared"] = runtime
    else:
        inbox_store = runtime["inbox"]
        domain_store = runtime["domain"]
        coordinator = runtime["coordinator"]
    coordinator.configure(options.get(CONF_CALENDAR_URL) or None)
    domain_store.set_holiday_region(options.get(CONF_HOLIDAY_REGION))
    hass.data[DOMAIN][entry.entry_id] = runtime

    async def _scheduled_refresh(_now) -> None:
        await coordinator.async_refresh_all()

    entry.async_on_unload(
        async_track_time_interval(
            hass,
            _scheduled_refresh,
            timedelta(hours=options.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS)),
        )
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    if not hass.data[DOMAIN].get("views_registered"):
        static_dir = Path(__file__).parent / "frontend"
        await hass.http.async_register_static_paths(
            [StaticPathConfig("/local_shops_static", str(static_dir), cache_headers=False)]
        )
        register_views(hass, inbox_store, domain_store, coordinator, upload_dir)
        hass.data[DOMAIN]["views_registered"] = True

    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Local Shops",
        sidebar_icon="mdi:store-clock",
        frontend_url_path=PANEL_URL_PATH,
        config={
            "city_name": options.get(CONF_CITY_NAME, entry.title),
            "_panel_custom": {
                "name": "local-shops",
                "embed_iframe": False,
                "trust_external": False,
                "handle_safe_area": False,
                "module_url": PANEL_MODULE_URL,
            },
        },
        require_admin=False,
        update=True,
    )

    # Establish the calendar baseline promptly instead of waiting one interval.
    if options.get(CONF_CALENDAR_URL):
        hass.async_create_background_task(
            coordinator.async_refresh_all(), "Local Shops initial refresh"
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the scheduler and entry runtime without requiring a restart."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove integration-owned frontend registration."""
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload after options change."""
    await hass.config_entries.async_reload(entry.entry_id)
