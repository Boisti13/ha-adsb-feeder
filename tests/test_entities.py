"""Entities: values from readsb's files and the agent, availability, problems."""

from __future__ import annotations

from datetime import timedelta
import time

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.adsb_feeder.const import DOMAIN

from .conftest import agent, fixture, mock_feeder, stats


def state(hass: HomeAssistant, entity_id: str) -> str:
    """State of an entity that must exist."""
    st = hass.states.get(entity_id)
    assert st is not None, entity_id
    return st.state


async def refresh(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Let the next poll run."""
    freezer.tick(timedelta(seconds=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_readsb_values(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    assert state(hass, "sensor.feeder_messages") == "860.9"
    assert state(hass, "sensor.feeder_aircraft") == "69"
    assert state(hass, "sensor.feeder_aircraft_with_position") == "63"
    assert state(hass, "sensor.feeder_mlat_aircraft") == "1"
    assert float(state(hass, "sensor.feeder_maximum_range")) == 335.366  # km
    assert state(hass, "sensor.feeder_signal") == "-11.0"
    assert state(hass, "sensor.feeder_peak_signal") == "-1.1"
    assert state(hass, "sensor.feeder_noise") == "-24.3"
    assert state(hass, "sensor.feeder_strong_signals") == "2.5"
    assert state(hass, "sensor.feeder_gain") == "49.6"
    assert state(hass, "binary_sensor.feeder_receiving") == "on"
    assert state(hass, "binary_sensor.feeder_problem") == "off"


async def test_device(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), setup_feeder.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert (DOMAIN, setup_feeder.entry_id) in device.identifiers
    assert device.sw_version == "3.16.22"
    assert device.configuration_url == "http://192.168.1.50/tar1090/"


async def test_feeds_from_stats_prom(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    assert state(hass, "binary_sensor.feeder_feed_adsb_fi") == "on"
    assert state(hass, "binary_sensor.feeder_feed_adsb_lol") == "on"
    feed = hass.states.get("binary_sensor.feeder_feed_ads_b_exchange")
    assert feed.state == "on"
    assert feed.attributes["server"] == "feed1.adsbexchange.com:30004"
    assert feed.attributes["bytes_per_second"] > 0
    fi = hass.states.get("binary_sensor.feeder_feed_adsb_fi")
    assert fi.attributes["network_sees_feed"] is True
    assert fi.attributes["network_messages_per_second"] > 0


async def test_feed_down_is_a_problem(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    prom = fixture("stats.prom").replace(
        'host="in.adsb.lol",port="30004"} 23741', 'host="in.adsb.lol",port="30004"} 0'
    )
    mock_feeder(aioclient_mock, prom=prom)
    await refresh(hass, freezer)
    assert state(hass, "binary_sensor.feeder_feed_adsb_lol") == "off"
    problem = hass.states.get("binary_sensor.feeder_problem")
    assert problem.state == "on"
    assert problem.attributes["problems"] == ["feed to adsb.lol down"]


async def test_agent_values(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    assert state(hass, "sensor.feeder_cpu_temperature") == "38.6"
    assert state(hass, "sensor.feeder_cpu_usage") == "9.1"
    assert state(hass, "sensor.feeder_memory_usage") == "55.7"
    assert state(hass, "sensor.feeder_disk_usage") == "12.9"
    assert state(hass, "sensor.feeder_wi_fi_signal") == "-71.0"
    assert state(hass, "sensor.feeder_last_boot") not in ("unknown", "unavailable")
    assert state(hass, "binary_sensor.feeder_sdr_stick") == "on"
    assert state(hass, "binary_sensor.feeder_under_voltage") == "off"
    assert state(hass, "binary_sensor.feeder_throttled") == "off"
    for net in ("adsb_fi", "adsb_lol", "ads_b_exchange"):
        assert state(hass, f"binary_sensor.feeder_mlat_{net}") == "on"
    mlat = hass.states.get("binary_sensor.feeder_mlat_adsb_fi")
    assert mlat.attributes["network_sees_mlat"] is True


async def test_without_agent(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
):
    """Any readsb feeder: readsb's values and feeds, nothing of the agent."""
    mock_feeder(aioclient_mock, agent_json=None)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "sensor.feeder_messages") == "860.9"
    assert state(hass, "binary_sensor.feeder_feed_adsb_fi") == "on"
    assert hass.states.get("sensor.feeder_cpu_temperature") is None
    assert hass.states.get("binary_sensor.feeder_mlat_adsb_fi") is None
    assert hass.states.get("binary_sensor.feeder_under_voltage") is None
    assert state(hass, "binary_sensor.feeder_problem") == "off"


async def test_agent_added_later(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    mock_feeder(aioclient_mock, agent_json=None)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    mock_feeder(aioclient_mock)
    await refresh(hass, freezer)
    assert state(hass, "sensor.feeder_cpu_temperature") == "38.6"
    assert state(hass, "binary_sensor.feeder_mlat_adsb_lol") == "on"


async def test_problems(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    doc = agent(stick=False)
    doc["host"] = doc["host"] | {"throttled": 0x50005}
    doc["mlat"] = [
        m | {"state": "stopped"} if m["network"] == "adsb.fi" else m for m in doc["mlat"]
    ]
    mock_feeder(aioclient_mock, agent_json=doc)
    await refresh(hass, freezer)
    assert state(hass, "binary_sensor.feeder_sdr_stick") == "off"
    assert state(hass, "binary_sensor.feeder_mlat_adsb_fi") == "off"
    uv = hass.states.get("binary_sensor.feeder_under_voltage")
    assert uv.state == "on"
    assert uv.attributes == uv.attributes | {"since_boot": True, "flags": "0x50005"}
    assert state(hass, "binary_sensor.feeder_throttled") == "on"
    problem = hass.states.get("binary_sensor.feeder_problem")
    assert problem.attributes["problems"] == [
        "stick missing",
        "MLAT adsb.fi stopped",
        "under-voltage",
        "throttled",
    ]


async def test_agent_goes_silent(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    mock_feeder(aioclient_mock, agent_json=None)
    await refresh(hass, freezer)
    assert state(hass, "sensor.feeder_cpu_temperature") == "unavailable"
    assert state(hass, "binary_sensor.feeder_mlat_adsb_fi") == "unavailable"
    assert state(hass, "sensor.feeder_messages") == "860.9"  # readsb still answers
    problem = hass.states.get("binary_sensor.feeder_problem")
    assert problem.attributes["problems"] == ["status agent silent"]


async def test_readsb_stopped(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    mock_feeder(aioclient_mock, stats_json=stats(now=time.time() - 3600))
    await refresh(hass, freezer)
    assert state(hass, "sensor.feeder_messages") == "unavailable"
    assert state(hass, "binary_sensor.feeder_receiving") == "off"
    assert (
        "readsb not running"
        in hass.states.get("binary_sensor.feeder_problem").attributes["problems"]
    )


async def test_feeder_unreachable(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://192.168.1.50/tar1090/data/stats.json", exc=TimeoutError())
    await refresh(hass, freezer)
    assert state(hass, "sensor.feeder_messages") == "unavailable"
    assert state(hass, "binary_sensor.feeder_problem") == "unavailable"


async def test_no_messages(
    hass: HomeAssistant,
    setup_feeder: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
):
    s = stats()
    s["last1min"] = s["last1min"] | {"messages_valid": 0, "messages": 0}
    mock_feeder(aioclient_mock, stats_json=s)
    await refresh(hass, freezer)
    assert state(hass, "binary_sensor.feeder_receiving") == "off"
    assert hass.states.get("binary_sensor.feeder_problem").attributes["problems"] == ["no messages"]
