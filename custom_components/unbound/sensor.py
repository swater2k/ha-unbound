"""Sensoren."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfInformation, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import UnboundConfigEntry
from .coordinator import UnboundCoordinator, UnboundData
from .entity import UnboundEntity

PARALLEL_UPDATES = 0

TOTAL = SensorStateClass.TOTAL_INCREASING
MEAS = SensorStateClass.MEASUREMENT
DIAG = EntityCategory.DIAGNOSTIC

_MS: dict[str, Any] = {
    "native_unit_of_measurement": UnitOfTime.MILLISECONDS,
    "device_class": SensorDeviceClass.DURATION,
    "state_class": MEAS,
    "suggested_display_precision": 1,
}
_BYTES: dict[str, Any] = {
    "native_unit_of_measurement": UnitOfInformation.BYTES,
    "device_class": SensorDeviceClass.DATA_SIZE,
    "suggested_unit_of_measurement": UnitOfInformation.MEGABYTES,
    "suggested_display_precision": 1,
    "state_class": MEAS,
}
_PERCENT: dict[str, Any] = {
    "native_unit_of_measurement": PERCENTAGE,
    "state_class": MEAS,
    "suggested_display_precision": 1,
}


@dataclass(frozen=True, kw_only=True)
class UnboundSensorDescription(SensorEntityDescription):
    """``key`` verweist auf einen Wert aus UnboundData.values."""

    attrs_fn: Callable[[UnboundData], dict[str, Any] | None] | None = None


def _d(key: str, **kw: Any) -> UnboundSensorDescription:
    kw.setdefault("translation_key", key)
    return UnboundSensorDescription(key=key, **kw)


SENSORS: tuple[UnboundSensorDescription, ...] = (
    # Abfragen und Cache
    _d("queries_5m", state_class=MEAS, icon="mdi:dns",
       attrs_fn=lambda d: {"query_types": d.values.get("query_types") or {}}),
    _d("queries_1h", state_class=MEAS, icon="mdi:dns"),
    _d("cache_hit_rate_5m", icon="mdi:database-check", **_PERCENT),
    _d("cache_hit_rate_total", icon="mdi:database-check", entity_registry_enabled_default=False,
       **_PERCENT),
    _d("queries_total", state_class=TOTAL, icon="mdi:dns"),
    _d("cache_hits_total", state_class=TOTAL, icon="mdi:database-check",
       entity_registry_enabled_default=False),
    _d("cache_miss_total", state_class=TOTAL, icon="mdi:database-remove",
       entity_registry_enabled_default=False),
    _d("prefetch_total", state_class=TOTAL, icon="mdi:database-arrow-down",
       entity_registry_enabled_default=False),
    _d("expired_total", state_class=TOTAL, icon="mdi:database-clock",
       entity_registry_enabled_default=False),
    _d("recursive_replies_total", state_class=TOTAL, icon="mdi:sitemap",
       entity_registry_enabled_default=False),
    # Antwortcodes
    _d("servfail_1h", state_class=MEAS, icon="mdi:alert-circle"),
    _d("rcode_servfail_total", state_class=TOTAL, icon="mdi:alert-circle",
       entity_registry_enabled_default=False),
    _d("rcode_nxdomain_total", state_class=TOTAL, icon="mdi:help-circle"),
    _d("rcode_noerror_total", state_class=TOTAL, icon="mdi:check-circle",
       entity_registry_enabled_default=False),
    _d("rcode_refused_total", state_class=TOTAL, icon="mdi:cancel",
       entity_registry_enabled_default=False),
    _d("rcode_formerr_total", state_class=TOTAL, icon="mdi:alert",
       entity_registry_enabled_default=False),
    _d("rcode_nodata_total", state_class=TOTAL, icon="mdi:database-off",
       entity_registry_enabled_default=False),
    # DNSSEC
    _d("dnssec_secure_total", state_class=TOTAL, icon="mdi:shield-check"),
    _d("dnssec_bogus_24h", state_class=MEAS, icon="mdi:shield-alert"),
    _d("dnssec_bogus_total", state_class=TOTAL, icon="mdi:shield-alert",
       entity_registry_enabled_default=False),
    _d("rrset_bogus_total", state_class=TOTAL, icon="mdi:shield-alert",
       entity_registry_enabled_default=False),
    # Laufzeit
    _d("response_time_median_1h", icon="mdi:timer-outline", **_MS),
    _d("response_time_p95_1h", icon="mdi:timer-alert-outline", **_MS),
    _d("recursion_time_avg", icon="mdi:timer-outline", entity_registry_enabled_default=False,
       **_MS),
    _d("recursion_time_median", icon="mdi:timer-outline", entity_registry_enabled_default=False,
       **_MS),
    _d("requestlist_current", state_class=MEAS, icon="mdi:format-list-numbered"),
    _d("requestlist_max", state_class=MEAS, icon="mdi:format-list-numbered",
       entity_registry_enabled_default=False),
    _d("requestlist_overwritten_total", state_class=TOTAL, icon="mdi:playlist-remove",
       entity_registry_enabled_default=False),
    _d("requestlist_exceeded_total", state_class=TOTAL, icon="mdi:playlist-remove"),
    # Abfragetypen und Transport
    _d("query_type_a_total", state_class=TOTAL, icon="mdi:tag",
       entity_registry_enabled_default=False),
    _d("query_type_aaaa_total", state_class=TOTAL, icon="mdi:tag",
       entity_registry_enabled_default=False),
    _d("query_type_https_total", state_class=TOTAL, icon="mdi:tag",
       entity_registry_enabled_default=False),
    _d("query_type_ptr_total", state_class=TOTAL, icon="mdi:tag",
       entity_registry_enabled_default=False),
    _d("queries_tcp_total", state_class=TOTAL, icon="mdi:transit-connection-variant",
       entity_registry_enabled_default=False),
    _d("queries_tls_total", state_class=TOTAL, icon="mdi:lock-check",
       entity_registry_enabled_default=False),
    _d("queries_ipv6_total", state_class=TOTAL, icon="mdi:ip-outline",
       entity_registry_enabled_default=False),
    _d("queries_ratelimited_total", state_class=TOTAL, icon="mdi:speedometer-slow"),
    _d("unwanted_queries_total", state_class=TOTAL, icon="mdi:filter-remove",
       entity_registry_enabled_default=False),
    _d("unwanted_replies_total", state_class=TOTAL, icon="mdi:filter-remove"),
    # Caches und Speicher
    _d("msg_cache_entries", state_class=MEAS, icon="mdi:database"),
    _d("rrset_cache_entries", state_class=MEAS, icon="mdi:database"),
    _d("infra_cache_entries", state_class=MEAS, icon="mdi:database",
       entity_registry_enabled_default=False),
    _d("key_cache_entries", state_class=MEAS, icon="mdi:key-chain",
       entity_registry_enabled_default=False),
    _d("memory_total", entity_category=DIAG, **_BYTES),
    _d("memory_rrset_cache", entity_category=DIAG, entity_registry_enabled_default=False,
       **_BYTES),
    _d("memory_message_cache", entity_category=DIAG, entity_registry_enabled_default=False,
       **_BYTES),
    # Prozess
    _d("started", device_class=SensorDeviceClass.TIMESTAMP, entity_category=DIAG),
    _d("version", entity_category=DIAG, icon="mdi:tag-check",
       attrs_fn=lambda d: {"modules": d.values.get("modules") or [],
                           "threads": d.values.get("threads")}),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnboundConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(UnboundSensor(coordinator, entry, desc) for desc in SENSORS)


class UnboundSensor(UnboundEntity, SensorEntity):
    entity_description: UnboundSensorDescription

    def __init__(
        self,
        coordinator: UnboundCoordinator,
        entry: UnboundConfigEntry,
        description: UnboundSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.coordinator.data.values.get(self.entity_description.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
