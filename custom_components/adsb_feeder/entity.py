"""Base entity: everything belongs to the one feeder device."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import FeederCoordinator


def readsb_version(receiver: dict) -> str | None:
    """'3.16.22 wiedehopf git: …' → '3.16.22'."""
    version = str(receiver.get("version") or "").split()
    return version[0] if version else None


class FeederEntity(CoordinatorEntity[FeederCoordinator]):
    """An entity of the feeder."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FeederCoordinator, key: str) -> None:
        """IDs from the entry's own ID, not its address, so a move keeps them."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL,
            sw_version=readsb_version(coordinator.data.receiver),
            configuration_url=coordinator.client.map_url,
        )
