"""Shared fixtures: a mocked feeder answering with recorded readsb files and agent document."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.adsb_feeder.const import CONF_DATA_URL, DOMAIN

HOST = "192.168.1.50"
DATA = f"http://{HOST}/tar1090/data"
AGENT = f"http://{HOST}:30180/status.json"
UNIQUE_ID = f"{HOST}/tar1090/data"
FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> Any:
    """A recorded file; JSON parsed."""
    text = (FIXTURES / name).read_text()
    return json.loads(text) if name.endswith(".json") else text


def stats(**changes: Any) -> dict[str, Any]:
    """stats.json written just now, with changes."""
    data = fixture("stats.json") | {"now": time.time()}
    data.update(changes)
    return data


def agent(**changes: Any) -> dict[str, Any]:
    """The agent's document written just now, with changes."""
    data = fixture("agent.json") | {"t": time.time()}
    data.update(changes)
    return data


def mock_feeder(
    mock: AiohttpClientMocker,
    *,
    data: str = DATA,
    stats_json: dict | None = None,
    prom: str | None = None,
    agent_json: dict | bool | None = True,
) -> None:
    """Answer like a readsb feeder; agent_json=None: no agent."""
    mock.clear_requests()
    mock.get(f"{data}/stats.json", json=stats_json if stats_json is not None else stats())
    mock.get(f"{data}/receiver.json", json=fixture("receiver.json"))
    mock.get(f"{data}/stats.prom", text=prom if prom is not None else fixture("stats.prom"))
    if agent_json is None:
        mock.get(AGENT, status=404)
    else:
        mock.get(AGENT, json=agent() if agent_json is True else agent_json)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    return


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Add a configured feeder."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="feeder",
        unique_id=UNIQUE_ID,
        version=2,
        data={CONF_HOST: HOST, CONF_DATA_URL: DATA},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def setup_feeder(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> MockConfigEntry:
    """Set up the feeder in Home Assistant."""
    mock_feeder(aioclient_mock)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
