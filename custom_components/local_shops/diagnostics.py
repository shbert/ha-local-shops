"""Privacy-aware diagnostics for Local Shops."""

from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_CALENDAR_URL, DOMAIN


async def async_get_config_entry_diagnostics(hass, entry):
    """Return configuration and source health without private feed credentials."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    domain = runtime["domain"].data()
    coordinator = runtime["coordinator"]
    sources = [
        {
            "id": source.get("id"),
            "shop_id": source.get("shop_id"),
            "kind": source.get("kind"),
            "authority": source.get("authority"),
            "monitor": source.get("monitor"),
            "last_checked": source.get("last_checked"),
            "last_changed": source.get("last_changed"),
            "last_error": source.get("last_error"),
            "has_snapshot": bool(source.get("snapshot")),
        }
        for source in domain.get("sources", [])
    ]
    return {
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options)},
            {CONF_CALENDAR_URL},
        ),
        "city_name": domain.get("city_name"),
        "counts": {
            "shops": len(domain.get("shops", [])),
            "facts": len(domain.get("facts", [])),
            "city_events": len(domain.get("events", [])) + len(domain.get("discovered_events", [])),
            "sources": len(domain.get("sources", [])),
            "open_proposals": sum(
                item.get("status") == "new" for item in runtime["inbox"].items()
            ),
        },
        "coordinator": {
            "last_run": coordinator.last_run,
            "last_summary": coordinator.last_summary,
        },
        "sources": sources,
    }
