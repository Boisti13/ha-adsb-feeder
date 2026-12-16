"""Diagnostics: the last answers, without the receiver's position."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import FeederConfigEntry

TO_REDACT = {"lat", "lon", "host"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FeederConfigEntry
) -> dict[str, Any]:
    """Return the entry and the feeder's last answers."""
    data = entry.runtime_data.data
    return {
        "entry": dict(entry.data),
        "options": dict(entry.options),
        "data": async_redact_data(asdict(data) if data else {}, TO_REDACT),
    }
