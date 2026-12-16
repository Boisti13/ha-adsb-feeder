"""Reads a readsb feeder over HTTP: stats.json, receiver.json, stats.prom and the agent's file."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import re
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from .const import AGENT_PATH, AGENT_PORT, DATA_PATHS

TIMEOUT = aiohttp.ClientTimeout(total=10)

# readsb_net_connector_status{host="feed.adsb.fi",port="30004"} 23571
_CONNECTOR = re.compile(
    r'^readsb_net_connector_status\{host="([^"]+)",port="(\d+)"\}\s+([0-9.eE+-]+)\s*$', re.M
)


class FeederError(Exception):
    """Base error."""


class FeederConnectionError(FeederError):
    """Nothing answers at the address."""


class FeederNotFound(FeederError):
    """Something answers, but no readsb data was found."""


def base_url(host: str) -> str:
    """Turn what the user typed into http://host[:port][/path], no trailing slash."""
    host = host.strip().rstrip("/")
    if not host.startswith(("http://", "https://")):
        host = f"http://{host}"
    return host


def origin(url: str) -> str:
    """scheme://host[:port] of a URL."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def candidate_data_urls(host: str) -> list[str]:
    """Where readsb's data folder may be, most likely first."""
    url = base_url(host)
    root = origin(url)
    path = urlsplit(url).path.rstrip("/")
    out: list[str] = []
    if path:
        out.append(url if path.endswith("/data") else f"{url}/data")
    out += [f"{root}{p}" for p in DATA_PATHS]
    return list(dict.fromkeys(out))


def parse_connectors(text: str) -> dict[str, float]:
    """Readsb's --net-connector lines in stats.prom: "host:port" → seconds up (0 = down)."""
    return {f"{h}:{p}": float(v) for h, p, v in _CONNECTOR.findall(text)}


@dataclass
class FeederData:
    """One poll of a feeder."""

    stats: dict[str, Any]
    receiver: dict[str, Any] = field(default_factory=dict)
    connectors: dict[str, float] | None = None  # None: no stats.prom (not readsb)
    agent: dict[str, Any] | None = None  # None: no status agent answered


class FeederClient:
    """Talks to one feeder."""

    def __init__(self, session: aiohttp.ClientSession, data_url: str) -> None:
        """data_url: readsb's data folder, e.g. http://host/tar1090/data."""
        self._session = session
        self.data_url = data_url.rstrip("/")
        self.agent_url = f"http://{urlsplit(self.data_url).hostname}:{AGENT_PORT}{AGENT_PATH}"
        self.map_url = self.data_url.removesuffix("/data") + "/"

    async def _get(self, url: str, *, as_json: bool = True) -> Any:
        """GET a file; None when it isn't there (404 and the like)."""
        try:
            async with self._session.get(url, timeout=TIMEOUT) as resp:
                if resp.status >= 400:
                    return None
                if not as_json:
                    return await resp.text()
                try:
                    return await resp.json(content_type=None)
                except ValueError:
                    return None
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FeederConnectionError(str(err) or type(err).__name__) from err

    async def _optional(self, url: str, *, as_json: bool = True) -> Any:
        """Like _get, but a failure of an extra file never fails the poll."""
        try:
            return await self._get(url, as_json=as_json)
        except FeederConnectionError:
            return None

    async def fetch(self) -> FeederData:
        """Read readsb's statistics, then the optional files in parallel."""
        stats = await self._get(f"{self.data_url}/stats.json")
        if not isinstance(stats, dict) or "now" not in stats:
            raise FeederNotFound(f"{self.data_url}/stats.json: no readsb statistics")
        receiver, prom, agent = await asyncio.gather(
            self._optional(f"{self.data_url}/receiver.json"),
            self._optional(f"{self.data_url}/stats.prom", as_json=False),
            self._optional(self.agent_url),
        )
        return FeederData(
            stats=stats,
            receiver=receiver if isinstance(receiver, dict) else {},
            connectors=parse_connectors(prom) if isinstance(prom, str) else None,
            agent=agent if isinstance(agent, dict) else None,
        )


async def find_feeder(session: aiohttp.ClientSession, host: str) -> tuple[FeederClient, FeederData]:
    """Try the likely data folders; return the first that has readsb's statistics."""
    reachable = False
    for url in candidate_data_urls(host):
        client = FeederClient(session, url)
        try:
            return client, await client.fetch()
        except FeederNotFound:
            reachable = True
        except FeederConnectionError:
            continue
    if reachable:
        raise FeederNotFound(f"no readsb statistics at {host}")
    raise FeederConnectionError(f"{host} doesn't answer")
