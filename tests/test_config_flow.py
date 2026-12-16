"""Config flow: finding readsb's data folder, errors, reconfigure, options."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.adsb_feeder.api import candidate_data_urls, parse_connectors
from custom_components.adsb_feeder.const import CONF_DATA_URL, CONF_SCAN_INTERVAL, DOMAIN

from .conftest import DATA, HOST, UNIQUE_ID, fixture, mock_feeder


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

    mock_feeder(aioclient_mock, data="http://10.0.0.9/tar1090/data")
    aioclient_mock.get("http://10.0.0.9:30180/status.json", status=404)
    result = await setup_feeder.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.9"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_feeder"


async def test_options(hass: HomeAssistant, setup_feeder: MockConfigEntry):
    result = await hass.config_entries.options.async_init(setup_feeder.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_feeder.options[CONF_SCAN_INTERVAL] == 60
