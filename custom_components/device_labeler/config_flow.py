"""Settings for Home Assistant Device Labeler."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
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
    NAME,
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
        vol.Required("niimbot"): section(
            vol.Schema(
                {
                    vol.Required(CONF_LENGTH, default=SIZE_DEFAULTS[CONF_LENGTH]): _mm(10, 200),
                    vol.Required(CONF_HEIGHT, default=SIZE_DEFAULTS[CONF_HEIGHT]): _mm(6, 200),
                }
            ),
            {"collapsed": True},
        ),
        vol.Required("escpos"): section(
            vol.Schema(
                {
                    vol.Required(CONF_FICHERO_PAPER, default=PAPER_CONTINUOUS): sel.SelectSelector(
                        sel.SelectSelectorConfig(
                            options=[PAPER_CONTINUOUS, PAPER_STICKERS],
                            mode=sel.SelectSelectorMode.LIST,
                            translation_key="fichero_paper",
                        )
                    ),
                    vol.Required(
                        CONF_FICHERO_HEIGHT, default=SIZE_DEFAULTS[CONF_FICHERO_HEIGHT]
                    ): _mm(10, 100),
                }
            ),
            {"collapsed": True},
        ),
        vol.Required("links"): section(
            vol.Schema(
                {
                    vol.Optional(CONF_BASE_URL): _URL,
                    vol.Optional(CONF_SHORTENER_URL): _URL,
                    vol.Optional(CONF_SHORTENER_TOKEN): _PASSWORD,
                }
            ),
            {"collapsed": True},
        ),
    }
)


def _flat(user_input: dict[str, Any]) -> dict[str, Any]:
    """Store the settings without the sections of the form."""
    data: dict[str, Any] = {}
    for key, value in user_input.items():
        data.update(value if isinstance(value, dict) else {key: value})
    return data


def _nested(values: Mapping[str, Any]) -> dict[str, Any]:
    """Return stored settings in the sections of the form."""
    return {
        str(key): values if isinstance(field, section) else values.get(str(key))
        for key, field in SCHEMA.schema.items()
        if isinstance(field, section) or str(key) in values
    }


def _errors(data: dict[str, Any]) -> dict[str, str]:
    """Return the first problem; a field in a closed section cannot show its own."""
    if not data[CONF_FIELDS] and not data[CONF_QR]:
        return {CONF_FIELDS: "empty_label"}
    for key in (CONF_BASE_URL, CONF_SHORTENER_URL):
        if data.get(key) and not data[key].startswith(("http://", "https://")):
            return {"base": "invalid_url"}
    if data.get(CONF_SHORTENER_URL) and not data.get(CONF_SHORTENER_TOKEN):
        return {"base": "token_required"}
    return {}


class DeviceLabelerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the integration."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the printer and label contents."""
        data = _flat(user_input) if user_input is not None else None
        errors = _errors(data) if data is not None else {}
        if data is not None and not errors:
            return self.async_create_entry(title=NAME, data={}, options=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, _nested(data or {})),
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
        data = _flat(user_input) if user_input is not None else None
        errors = _errors(data) if data is not None else {}
        if data is not None and not errors:
            return self.async_create_entry(data=data)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, _nested(data or self.config_entry.options)
            ),
            errors=errors,
        )
