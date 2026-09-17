"""Basis-Entity."""

from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import UnboundConfigEntry
from .const import DOMAIN
from .coordinator import UnboundCoordinator


class UnboundEntity(CoordinatorEntity[UnboundCoordinator]):
    """Gemeinsame Geräteinformationen."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: UnboundCoordinator, entry: UnboundConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        version = None
        if coordinator.data is not None:
            version = coordinator.data.values.get("version")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Unbound",
            manufacturer="NLnet Labs",
            model="Unbound DNS",
            sw_version=version,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"http://{entry.data[CONF_HOST]}",
        )
