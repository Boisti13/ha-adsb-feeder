"""ADS-B Feeder: the health of your own readsb receiver in Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FeederClient
from .const import CONF_DATA_URL, DOMAIN
from .coordinator import FeederConfigEntry, FeederCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_migrate_entry(hass: HomeAssistant, entry: FeederConfigEntry) -> bool:
    """Version 1 built entity and device IDs from the address; version 2 from the entry's ID."""
    if entry.version > 2:
        return False  # from a newer release
    if entry.version == 1:
        old_prefix = f"{entry.unique_id}_"

        @callback
        def new_unique_id(entity: er.RegistryEntry) -> dict[str, str] | None:
            if not entity.unique_id.startswith(old_prefix):
                return None
            key = entity.unique_id.removeprefix(old_prefix)
            return {"new_unique_id": f"{entry.entry_id}_{key}"}

        await er.async_migrate_entries(hass, entry.entry_id, new_unique_id)
        devices = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
            if (DOMAIN, str(entry.unique_id)) in device.identifiers:
                devices.async_update_device(device.id, new_identifiers={(DOMAIN, entry.entry_id)})
        hass.config_entries.async_update_entry(entry, version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FeederConfigEntry) -> bool:
    """Set up one feeder."""
    client = FeederClient(async_get_clientsession(hass), entry.data[CONF_DATA_URL])
    coordinator = FeederCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FeederConfigEntry) -> bool:
    """Unload a feeder."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
