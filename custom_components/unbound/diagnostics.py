"""Diagnose-Download."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import UnboundConfigEntry
from .const import CONF_CONTROL_CERT, CONF_CONTROL_KEY, CONF_SERVER_CERT

TO_REDACT = {CONF_HOST, CONF_SERVER_CERT, CONF_CONTROL_CERT, CONF_CONTROL_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: UnboundConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data.coordinator
    data = coordinator.data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "last_update_success": coordinator.last_update_success,
        "fetched_at": data.fetched_at.isoformat() if data else None,
        "window_coverage_seconds": data.window_coverage if data else None,
        "counter_resets": data.resets if data else None,
        "values": {k: str(v) for k, v in data.values.items()} if data else None,
        "raw_stats": data.stats.values if data else None,
    }
