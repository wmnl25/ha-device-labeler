"""Settings for Device Labeler."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector as sel

from .const import (
    CONF_BASE_URL,
    CONF_FICHERO_HEIGHT,
    CONF_FICHERO_PAPER,
    CONF_FIELDS,
    CONF_HEIGHT,
    CONF_LENGTH,
    CONF_PRINTER,
    CONF_QR,
    CONF_SHORTENER_TOKEN,
    CONF_SHORTENER_URL,
    DEFAULT_FIELDS,
    DOMAIN,
    FIELDS,
    PAPER_CONTINUOUS,
    PAPER_STICKERS,
    PRINTER_DOMAINS,
    SIZE_DEFAULTS,
)

_URL = sel.TextSelector(sel.TextSelectorConfig(type=sel.TextSelectorType.URL))
_PASSWORD = sel.TextSelector(sel.TextSelectorConfig(type=sel.TextSelectorType.PASSWORD))



def _mm(low: int, high: int) -> sel.NumberSelector:
    return sel.NumberSelector(
        sel.NumberSelectorConfig(
            min=low, max=high, step=0.5, unit_of_measurement="mm", mode=sel.NumberSelectorMode.BOX
        )
    )


SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PRINTER): sel.DeviceSelector(
            sel.DeviceSelectorConfig(filter=[{"integration": domain} for domain in PRINTER_DOMAINS])
        ),
        vol.Required(CONF_FIELDS, default=DEFAULT_FIELDS): sel.SelectSelector(
            sel.SelectSelectorConfig(
                options=FIELDS,
                multiple=True,
                mode=sel.SelectSelectorMode.LIST,
                translation_key="fields",
            )
        ),
        vol.Required(CONF_QR, default=True): sel.BooleanSelector(),
        vol.Required(CONF_LENGTH, default=SIZE_DEFAULTS[CONF_LENGTH]): _mm(10, 200),
        vol.Required(CONF_HEIGHT, default=SIZE_DEFAULTS[CONF_HEIGHT]): _mm(6, 12),
        vol.Required(CONF_FICHERO_PAPER, default=PAPER_CONTINUOUS): sel.SelectSelector(
            sel.SelectSelectorConfig(
                options=[PAPER_CONTINUOUS, PAPER_STICKERS],
                mode=sel.SelectSelectorMode.LIST,
                translation_key="fichero_paper",
            )
        ),
        vol.Required(CONF_FICHERO_HEIGHT, default=SIZE_DEFAULTS[CONF_FICHERO_HEIGHT]): _mm(10, 100),
        vol.Optional(CONF_BASE_URL): _URL,
        vol.Optional(CONF_SHORTENER_URL): _URL,
        vol.Optional(CONF_SHORTENER_TOKEN): _PASSWORD,
    }
)


def _errors(data: dict[str, Any]) -> dict[str, str]:
    errors = {
        key: "invalid_url"
        for key in (CONF_BASE_URL, CONF_SHORTENER_URL)
        if data.get(key) and not data[key].startswith(("http://", "https://"))
    }
    if not data[CONF_FIELDS] and not data[CONF_QR]:
        errors[CONF_FIELDS] = "empty_label"
    if data.get(CONF_SHORTENER_URL) and not data.get(CONF_SHORTENER_TOKEN):
        errors[CONF_SHORTENER_TOKEN] = "token_required"
    return errors


class DeviceLabelerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the integration."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the printer and label contents."""
        errors = _errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            return self.async_create_entry(title="Device Labeler", data={}, options=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return DeviceLabelerOptionsFlow()


class DeviceLabelerOptionsFlow(OptionsFlow):
    """Change the settings; the next label uses them directly."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the same form with the current values."""
        errors = _errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
        )
