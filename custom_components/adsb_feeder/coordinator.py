"""Polls the feeder."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FeederClient, FeederData, FeederError
from .const import AGENT_MAX_AGE, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, STATS_MAX_AGE

_LOGGER = logging.getLogger(__name__)

type FeederConfigEntry = ConfigEntry[FeederCoordinator]


class FeederCoordinator(DataUpdateCoordinator[FeederData]):
    """One feeder, one poll."""

    config_entry: FeederConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FeederConfigEntry, client: FeederClient):
        """Set the poll interval from the options."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self.agent_seen = False  # the status agent answered at least once since setup

    async def _async_update_data(self) -> FeederData:
        try:
            data = await self.client.fetch()
        except FeederError as err:
            raise UpdateFailed(f"Feeder not reachable: {err}") from err
        if data.agent is not None:
            self.agent_seen = True
        return data

    # What the entities read -------------------------------------------------

    @property
    def stats_fresh(self) -> bool:
        """Readsb is still writing its statistics."""
        now = self.data.stats.get("now")
        return isinstance(now, (int, float)) and time.time() - now <= STATS_MAX_AGE

    @property
    def agent(self) -> dict[str, Any] | None:
        """The status agent's last file, if it is recent."""
        agent = self.data.agent
        if not agent:
            return None
        t = agent.get("t")
        if not isinstance(t, (int, float)) or time.time() - t > AGENT_MAX_AGE:
            return None
        return agent

    @property
    def agent_missing(self) -> bool:
        """The status agent answered before, but is silent or stale now."""
        return self.agent_seen and self.agent is None
