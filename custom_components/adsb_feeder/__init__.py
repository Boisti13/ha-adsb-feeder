"""ADS-B Feeder: the health of your own readsb receiver in Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FeederClient
from .const import CONF_DATA_URL
from .coordinator import FeederConfigEntry, FeederCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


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
