"""Setup, Entitäten, Fensterwerte, Buttons, Config-Flow."""

from __future__ import annotations

from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.unbound.const import DOMAIN
from custom_components.unbound.protocol import (
    UnboundConnectionError,
    UnboundStats,
    UnboundStatus,
)

from .conftest import ENTRY_DATA, HOST, REAL_STATS, STATUS_TEXT


def _stats(text: str = REAL_STATS) -> UnboundStats:
    return UnboundStats.from_text(text)


def _patch_client(stats_side_effect=None, status=None):
    """Patcht den Client-Aufbau in Setup und Config-Flow."""
    client = AsyncMock()
    client.stats = AsyncMock(side_effect=stats_side_effect or (lambda: _stats()))
    client.status = AsyncMock(return_value=status or UnboundStatus.from_text(STATUS_TEXT))
    client.send = AsyncMock(return_value="ok\n")

    stack = ExitStack()
    for target in (
        "custom_components.unbound.async_build_client",
        "custom_components.unbound.config_flow.async_build_client",
    ):
        stack.enter_context(patch(target, return_value=client))
    return stack, client


async def _setup(hass: HomeAssistant, entry, patcher) -> None:
    entry.add_to_hass(hass)
    with patcher:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_entities(hass: HomeAssistant, config_entry) -> None:
    patcher, _ = _patch_client()
    await _setup(hass, config_entry, patcher)
    assert config_entry.state is ConfigEntryState.LOADED

    assert hass.states.get("binary_sensor.unbound_reachable").state == "on"
    assert hass.states.get("binary_sensor.unbound_dnssec_problem").state == "unknown"
    assert hass.states.get("sensor.unbound_queries_total").state == "129.0"
    assert hass.states.get("sensor.unbound_nxdomain").state == "7.0"
    assert hass.states.get("sensor.unbound_dnssec_validated").state == "7.0"
    assert hass.states.get("sensor.unbound_message_cache_entries").state == "2911.0"
    assert hass.states.get("sensor.unbound_version").state == "1.22.0"
    assert hass.states.get("sensor.unbound_started").state.startswith("20")

    cache_rate = hass.states.get("sensor.unbound_cache_hit_rate_5_min")
    assert cache_rate.state == "unknown"  # erst ab dem zweiten Abruf

    queries = hass.states.get("sensor.unbound_queries_5_min")
    assert queries.attributes["query_types"] == {"A": 115, "AAAA": 14}

    # Speicher wird in MB angezeigt
    memory = hass.states.get("sensor.unbound_memory_usage")
    assert float(memory.state) == pytest.approx(2.201740, abs=0.001)

    reg = er.async_get(hass)
    assert reg.async_get("sensor.unbound_queries_type_a").disabled_by is not None
    # Buttons erscheinen nur, wenn Steuerbefehle erlaubt sind
    assert hass.states.get("button.unbound_flush_cache") is None


async def test_window_values_and_reset(hass: HomeAssistant, config_entry) -> None:
    newer = REAL_STATS.replace("total.num.queries=129", "total.num.queries=229").replace(
        "total.num.cachehits=7", "total.num.cachehits=87"
    )
    responses = [_stats(), _stats(newer)]
    patcher, client = _patch_client(stats_side_effect=responses)
    await _setup(hass, config_entry, patcher)

    coordinator = config_entry.runtime_data.coordinator
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.unbound_queries_5_min").state == "100.0"
    assert hass.states.get("sensor.unbound_cache_hit_rate_5_min").state == "80.0"

    # Unbound-Neustart: Zähler fallen zurück, das Fenster bleibt monoton
    restarted = REAL_STATS.replace("total.num.queries=129", "total.num.queries=10")
    client.stats = AsyncMock(return_value=_stats(restarted))
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.unbound_queries_5_min").state) == 110.0


async def test_control_buttons(hass: HomeAssistant, config_entry) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, options={"scan_interval": 30, "allow_control": True}
    )
    patcher, client = _patch_client()
    with patcher:
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

        await hass.services.async_call(
            "button", "press", {"entity_id": "button.unbound_flush_cache"}, blocking=True
        )
        await hass.async_block_till_done()
    client.send.assert_awaited_with("flush_zone .")


async def test_unreachable(hass: HomeAssistant, config_entry) -> None:
    patcher, _ = _patch_client(stats_side_effect=UnboundConnectionError("nope"))
    config_entry.add_to_hass(hass)
    with patcher:
        await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_config_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    # TLS an, aber keine Zertifikate
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**ENTRY_DATA, "use_tls": True}
    )
    assert result["errors"] == {"server_cert": "invalid_pem"}

    patcher, _ = _patch_client(stats_side_effect=UnboundConnectionError("nope"))
    with patcher:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["errors"] == {"base": "cannot_connect"}

    patcher, _ = _patch_client()
    with patcher:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == f"{HOST}:8953"


async def test_options_and_diagnostics(hass: HomeAssistant, config_entry) -> None:
    from custom_components.unbound.diagnostics import async_get_config_entry_diagnostics

    patcher, _ = _patch_client()
    await _setup(hass, config_entry, patcher)

    patcher, _ = _patch_client()
    with patcher:
        flow = await hass.config_entries.options.async_init(config_entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"scan_interval": 60, "allow_control": True}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {"scan_interval": 60, "allow_control": True}
    assert hass.states.get("button.unbound_reload_configuration") is not None

    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["entry"]["data"]["host"] == "**REDACTED**"
    assert diag["entry"]["data"]["control_key"] == "**REDACTED**"
    assert diag["raw_stats"]["total.num.queries"] == 129


async def test_status_failure_does_not_fail_update(hass: HomeAssistant, config_entry) -> None:
    """Nur stats ist Pflicht; ein fehlschlagender status-Befehl bleibt folgenlos."""
    from custom_components.unbound.protocol import UnboundCommandError

    patcher, client = _patch_client()
    await _setup(hass, config_entry, patcher)
    assert hass.states.get("sensor.unbound_version").state == "1.22.0"

    client.status = AsyncMock(side_effect=UnboundCommandError("busy"))
    await config_entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.unbound_reachable").state == "on"
    assert hass.states.get("sensor.unbound_version").state == "1.22.0"  # letzter Stand
    assert hass.states.get("sensor.unbound_queries_total").state == "129.0"


async def test_status_failure_on_first_start(hass: HomeAssistant, config_entry) -> None:
    from custom_components.unbound.protocol import UnboundCommandError

    patcher, client = _patch_client()
    client.status = AsyncMock(side_effect=UnboundCommandError("busy"))
    await _setup(hass, config_entry, patcher)
    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.unbound_version").state == "unknown"
    assert hass.states.get("sensor.unbound_queries_total").state == "129.0"
