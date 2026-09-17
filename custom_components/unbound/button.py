"""Steuerbefehle (nur wenn in den Optionen freigegeben)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import UnboundConfigEntry, control_allowed
from .coordinator import UnboundCoordinator
from .entity import UnboundEntity
from .protocol import UnboundError

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class UnboundButtonDescription(ButtonEntityDescription):
    command: str


BUTTONS: tuple[UnboundButtonDescription, ...] = (
    UnboundButtonDescription(
        key="flush_cache",
        translation_key="flush_cache",
        command="flush_zone .",
        icon="mdi:database-refresh",
    ),
    UnboundButtonDescription(
        key="reload",
        translation_key="reload",
        command="reload",
        icon="mdi:restart",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnboundConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if not control_allowed(entry):
        return
    coordinator = entry.runtime_data.coordinator
    async_add_entities(UnboundButton(coordinator, entry, desc) for desc in BUTTONS)


class UnboundButton(UnboundEntity, ButtonEntity):
    entity_description: UnboundButtonDescription

    def __init__(
        self,
        coordinator: UnboundCoordinator,
        entry: UnboundConfigEntry,
        description: UnboundButtonDescription,
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_send_command(self.entity_description.command)
        except UnboundError as err:
            raise HomeAssistantError(f"Unbound: {err}") from err
