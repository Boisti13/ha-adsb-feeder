"""Config flow: finding readsb's data folder, errors, reconfigure, options."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.adsb_feeder.api import candidate_data_urls, parse_connectors
from custom_components.adsb_feeder.const import CONF_DATA_URL, CONF_SCAN_INTERVAL, DOMAIN

from .conftest import DATA, HOST, UNIQUE_ID, agent, fixture, mock_feeder

NEW_HOST = "10.0.0.9"
NEW_DATA = f"http://{NEW_HOST}/tar1090/data"


def test_candidate_urls():
    assert candidate_data_urls("192.168.1.50") == [
        "http://192.168.1.50/tar1090/data",
        "http://192.168.1.50/data",
    ]
    assert candidate_data_urls("http://feeder:8080/") == [
        "http://feeder:8080/tar1090/data",
        "http://feeder:8080/data",
    ]
    assert candidate_data_urls("http://feeder/tar1090/")[0] == "http://feeder/tar1090/data"
    assert candidate_data_urls("http://feeder/skyaware/data")[0] == "http://feeder/skyaware/data"


def test_parse_connectors():
    connectors = parse_connectors(fixture("stats.prom"))
    assert list(connectors) == [
        "feed.adsb.fi:30004",
        "in.adsb.lol:30004",
        "feed1.adsbexchange.com:30004",
    ]
    assert all(up > 0 for up in connectors.values())
    assert parse_connectors("readsb_uptime 5\n") == {}


async def start(hass: HomeAssistant, host: str):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: host})


async def test_user_finds_tar1090(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker):
    mock_feeder(aioclient_mock)
    result = await start(hass, HOST)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "feeder"  # the agent's host name
    assert result["data"] == {CONF_HOST: HOST, CONF_DATA_URL: DATA}
    assert result["result"].unique_id == UNIQUE_ID


async def test_user_finds_root_data_without_agent(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Ultrafeeder: tar1090 at the root of port 8080, no agent."""
    mock_feeder(aioclient_mock, data="http://feeder.local:8080/data", agent_json=None)
    aioclient_mock.get("http://feeder.local:8080/tar1090/data/stats.json", status=404)
    aioclient_mock.get("http://feeder.local:30180/status.json", status=404)
    result = await start(hass, "feeder.local:8080")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "feeder.local"
    assert result["data"][CONF_DATA_URL] == "http://feeder.local:8080/data"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"status": 404}, "not_readsb"),
        ({"text": "<html>"}, "not_readsb"),
        ({"json": {"some": "thing"}}, "not_readsb"),
    ],
)
async def test_user_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, answer: dict, error: str
):
    for url in candidate_data_urls(HOST):
        aioclient_mock.get(f"{url}/stats.json", **answer)
    result = await start(hass, HOST)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_feeder(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_already_configured(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry
):
    mock_feeder(aioclient_mock)
    result = await start(hass, HOST)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, setup_feeder: MockConfigEntry
):
    mock_feeder(aioclient_mock)
    result = await setup_feeder.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f"http://{HOST}/tar1090/"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert setup_feeder.data[CONF_HOST] == f"http://{HOST}/tar1090/"


def registry_ids(hass: HomeAssistant, entry: MockConfigEntry) -> tuple[dict, set]:
    """Return the entry's entities (registry ID -> entity ID) and device IDs."""
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return {e.id: e.entity_id for e in entities}, {d.id for d in devices}


async def test_reconfigure_new_address(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, setup_feeder: MockConfigEntry
):
    """The feeder moved: same entities and device, and its old address is free again."""
    before = registry_ids(hass, setup_feeder)
    assert before[0]

    mock_feeder(aioclient_mock, data=NEW_DATA)
    aioclient_mock.get(f"http://{NEW_HOST}:30180/status.json", json=agent())
    result = await setup_feeder.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: NEW_HOST}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert setup_feeder.data == {CONF_HOST: NEW_HOST, CONF_DATA_URL: NEW_DATA}
    assert setup_feeder.unique_id == f"{NEW_HOST}/tar1090/data"
    assert setup_feeder.state is config_entries.ConfigEntryState.LOADED
    assert registry_ids(hass, setup_feeder) == before

    mock_feeder(aioclient_mock)
    result = await start(hass, HOST)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(registry_ids(hass, result["result"])[0]) == len(before[0])
    assert registry_ids(hass, setup_feeder) == before


async def test_reconfigure_address_of_other_feeder(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, setup_feeder: MockConfigEntry
):
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{NEW_HOST}/tar1090/data",
        version=2,
        data={CONF_HOST: NEW_HOST, CONF_DATA_URL: NEW_DATA},
    ).add_to_hass(hass)
    mock_feeder(aioclient_mock, data=NEW_DATA)
    aioclient_mock.get(f"http://{NEW_HOST}:30180/status.json", status=404)
    result = await setup_feeder.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: NEW_HOST}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert setup_feeder.data == {CONF_HOST: HOST, CONF_DATA_URL: DATA}
    assert setup_feeder.unique_id == UNIQUE_ID


async def test_migrate_from_version_1(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker):
    """Entities and device made by v0.1.x are kept, custom entity IDs too."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="feeder",
        unique_id=UNIQUE_ID,
        version=1,
        data={CONF_HOST: HOST, CONF_DATA_URL: DATA},
    )
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, UNIQUE_ID)}
    )
    old = er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{UNIQUE_ID}_messages",
        config_entry=entry,
        device_id=device.id,
        suggested_object_id="my_own_name",
    )
    mock_feeder(aioclient_mock)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 2
    entities, devices = registry_ids(hass, entry)
    assert devices == {device.id}
    assert entities[old.id] == "sensor.my_own_name"
    assert hass.states.get("sensor.my_own_name").state not in ("unavailable", "unknown")
    for entity in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        assert entity.unique_id.startswith(f"{entry.entry_id}_")


async def test_options(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    result = await hass.config_entries.options.async_init(setup_feeder.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_feeder.options[CONF_SCAN_INTERVAL] == 60
