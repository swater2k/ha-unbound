"""Unbound-DNS-Integration für Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_ALLOW_CONTROL,
    CONF_CONTROL_CERT,
    CONF_CONTROL_KEY,
    CONF_SCAN_INTERVAL,
    CONF_SERVER_CERT,
    CONF_USE_TLS,
    DEFAULT_SCAN_INTERVAL,
)
from .coordinator import UnboundCoordinator
from .protocol import UnboundControlClient, create_ssl_context

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]


@dataclass(slots=True)
class UnboundRuntimeData:
    coordinator: UnboundCoordinator


type UnboundConfigEntry = ConfigEntry[UnboundRuntimeData]


async def async_build_client(hass: HomeAssistant, data: dict) -> UnboundControlClient:
    """Client inklusive TLS-Kontext erzeugen (Dateizugriffe im Executor)."""
    context = None
    if data.get(CONF_USE_TLS, True):
        context = await hass.async_add_executor_job(
            create_ssl_context,
            data[CONF_SERVER_CERT],
            data[CONF_CONTROL_CERT],
            data[CONF_CONTROL_KEY],
        )
    return UnboundControlClient(data[CONF_HOST], data[CONF_PORT], context)


async def async_setup_entry(hass: HomeAssistant, entry: UnboundConfigEntry) -> bool:
    client = await async_build_client(hass, dict(entry.data))
    coordinator = UnboundCoordinator(
        hass, entry, client, entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = UnboundRuntimeData(coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: UnboundConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def control_allowed(entry: UnboundConfigEntry) -> bool:
    return bool(entry.options.get(CONF_ALLOW_CONTROL, False))
