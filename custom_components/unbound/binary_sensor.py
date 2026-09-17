"""Binary-Sensoren."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import UnboundConfigEntry
from .coordinator import UnboundCoordinator
from .entity import UnboundEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnboundConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [UnboundReachable(coordinator, entry), UnboundDnssecProblem(coordinator, entry)]
    )


class UnboundReachable(UnboundEntity, BinarySensorEntity):
    """Ob der Kontrollkanal antwortet."""

    _attr_translation_key = "reachable"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: UnboundCoordinator, entry: UnboundConfigEntry) -> None:
        super().__init__(coordinator, entry, "reachable")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success


class UnboundDnssecProblem(UnboundEntity, BinarySensorEntity):
    """An, wenn Unbound in den letzten 24 Stunden DNSSEC-Fehler gemeldet hat."""

    _attr_translation_key = "dnssec_problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: UnboundCoordinator, entry: UnboundConfigEntry) -> None:
        super().__init__(coordinator, entry, "dnssec_problem")

    @property
    def is_on(self) -> bool | None:
        bogus = self.coordinator.data.values.get("dnssec_bogus_24h")
        return None if bogus is None else bogus > 0
