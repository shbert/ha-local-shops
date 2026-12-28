"""UI configuration for Local Shops."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from .calendar_feed import fetch_calendar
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
)
from .public_holidays import REGIONS

HOLIDAY_REGIONS = ("", *REGIONS)


def _schema(values: dict[str, Any] | None = None) -> vol.Schema:
    values = values or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_CITY_NAME, default=values.get(CONF_CITY_NAME, DEFAULT_CITY_NAME)
            ): str,
            vol.Optional(
                CONF_CALENDAR_URL, default=values.get(CONF_CALENDAR_URL, "")
            ): str,
            vol.Optional(
                CONF_HOLIDAY_REGION, default=values.get(CONF_HOLIDAY_REGION, "")
            ): vol.In(HOLIDAY_REGIONS),
            vol.Required(
                CONF_REFRESH_HOURS,
                default=values.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS),
            ): vol.All(
                vol.Coerce(int), vol.Range(min=MIN_REFRESH_HOURS, max=MAX_REFRESH_HOURS)
            ),
        }
    )


async def _validate(hass, data: dict[str, Any]) -> dict[str, Any]:
    calendar_url = str(data.get(CONF_CALENDAR_URL, "")).strip()
    result = {**data, CONF_CALENDAR_URL: calendar_url}
    result[CONF_CITY_NAME] = str(data.get(CONF_CITY_NAME, "")).strip()
    if not result[CONF_CITY_NAME]:
        raise ValueError("city name is required")
    if calendar_url:
        await fetch_calendar(hass, calendar_url)
    return result


def _ai_task_placeholders(hass) -> dict[str, str]:
    """Report whether an AI-Task-capable integration is available."""
    entity_ids = hass.states.async_entity_ids("ai_task")
    if entity_ids:
        return {"ai_status": f"AI-Unterstützung verfügbar ({len(entity_ids)} AI-Task-Entität(en) erkannt)."}
    return {
        "ai_status": (
            "Keine AI-Task-Integration gefunden. Deterministische Quellenprüfung und alle manuellen "
            "Funktionen arbeiten trotzdem. Für AI-Vorschläge (Freitext-Eingaben und unstrukturierte "
            "Stadtquellen) bitte eine AI-Task-fähige Integration wie OpenAI Conversation oder Google "
            "Generative AI einrichten und dort eine bevorzugte AI-Task-Entität wählen."
        )
    }


class LocalShopsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle setup and YAML import."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Create the single Local Shops entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            try:
                data = await _validate(self.hass, user_input)
            except ValueError:
                errors["base"] = "city_required"
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=data[CONF_CITY_NAME], data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input),
            errors=errors,
            description_placeholders=_ai_task_placeholders(self.hass),
        )

    async def async_step_import(self, import_data: dict[str, Any]):
        """Migrate legacy YAML to a config entry once."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        data = {
            CONF_CITY_NAME: str(import_data.get(CONF_CITY_NAME, DEFAULT_CITY_NAME)).strip(),
            CONF_CALENDAR_URL: str(import_data.get(CONF_CALENDAR_URL, "")).strip(),
            CONF_REFRESH_HOURS: import_data.get(
                CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS
            ),
        }
        return self.async_create_entry(title=data[CONF_CITY_NAME], data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options handler."""
        return LocalShopsOptionsFlow()


class LocalShopsOptionsFlow(config_entries.OptionsFlow):
    """Edit calendar and refresh policy from the integration UI."""

    async def async_step_init(self, user_input=None):
        """Manage Local Shops options."""
        current = {**self.config_entry.data, **self.config_entry.options}
        errors = {}
        if user_input is not None:
            try:
                options = await _validate(self.hass, user_input)
            except ValueError:
                errors["base"] = "city_required"
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="", data=options)
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(user_input or current),
            errors=errors,
            description_placeholders=_ai_task_placeholders(self.hass),
        )
