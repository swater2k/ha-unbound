"""Config- und Options-Flow."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from . import async_build_client
from .const import (
    CONF_ALLOW_CONTROL,
    CONF_CONTROL_CERT,
    CONF_CONTROL_KEY,
    CONF_SCAN_INTERVAL,
    CONF_SERVER_CERT,
    CONF_USE_TLS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .protocol import UnboundCommandError, UnboundConnectionError

_LOGGER = logging.getLogger(__name__)

_PEM = TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT, multiline=True))


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): TextSelector(),
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_USE_TLS, default=defaults.get(CONF_USE_TLS, True)): BooleanSelector(),
            vol.Optional(
                CONF_SERVER_CERT,
                description={"suggested_value": defaults.get(CONF_SERVER_CERT, "")},
            ): _PEM,
            vol.Optional(
                CONF_CONTROL_CERT,
                description={"suggested_value": defaults.get(CONF_CONTROL_CERT, "")},
            ): _PEM,
            vol.Optional(
                CONF_CONTROL_KEY,
                description={"suggested_value": defaults.get(CONF_CONTROL_KEY, "")},
            ): _PEM,
        }
    )


def _normalize(user_input: dict[str, Any]) -> dict[str, Any]:
    data = dict(user_input)
    data[CONF_HOST] = data[CONF_HOST].strip()
    data[CONF_PORT] = int(data[CONF_PORT])
    for key in (CONF_SERVER_CERT, CONF_CONTROL_CERT, CONF_CONTROL_KEY):
        data[key] = (data.get(key) or "").strip()
    return data


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, str]:
    """Verbindung testen; leeres Dict bedeutet Erfolg."""
    if data[CONF_USE_TLS]:
        missing = [
            key
            for key in (CONF_SERVER_CERT, CONF_CONTROL_CERT, CONF_CONTROL_KEY)
            if "BEGIN" not in data.get(key, "")
        ]
        if missing:
            return {missing[0]: "invalid_pem"}
    try:
        client = await async_build_client(hass, data)
        await client.stats()
    except UnboundConnectionError:
        return {"base": "cannot_connect"}
    except UnboundCommandError:
        return {"base": "invalid_response"}
    except (OSError, ValueError):
        return {CONF_SERVER_CERT: "invalid_pem"}
    except Exception:
        _LOGGER.exception("Unerwarteter Fehler bei der Validierung")
        return {"base": "unknown"}
    return {}


class UnboundConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _normalize(user_input)
            await self.async_set_unique_id(f"{data[CONF_HOST]}:{data[CONF_PORT]}")
            self._abort_if_unique_id_configured()
            if not (errors := await validate_input(self.hass, data)):
                return self.async_create_entry(title=f"Unbound ({data[CONF_HOST]})", data=data)
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _normalize(user_input)
            await self.async_set_unique_id(f"{data[CONF_HOST]}:{data[CONF_PORT]}")
            self._abort_if_unique_id_mismatch(reason="different_instance")
            if not (errors := await validate_input(self.hass, data)):
                return self.async_update_reload_and_abort(entry, data_updates=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(user_input or dict(entry.data)),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> UnboundOptionsFlow:
        return UnboundOptionsFlow()


class UnboundOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_ALLOW_CONTROL: bool(user_input.get(CONF_ALLOW_CONTROL, False)),
                }
            )
        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL, default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL,
                        max=MAX_SCAN_INTERVAL,
                        step=5,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_ALLOW_CONTROL, default=opts.get(CONF_ALLOW_CONTROL, False)
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
