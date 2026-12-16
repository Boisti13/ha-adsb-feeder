"""Constants for the ADS-B Feeder integration."""

from __future__ import annotations

DOMAIN = "adsb_feeder"
MANUFACTURER = "readsb"
MODEL = "ADS-B feeder"

CONF_DATA_URL = "data_url"
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 30  # seconds; readsb rewrites stats.json about once a second
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 600

# Where readsb's JSON lives behind a web server, tried in this order after
# the path the user typed: tar1090 (readsb's own install, ADSB.im), then the
# root (Ultrafeeder, which serves tar1090 at /).
DATA_PATHS = ("/tar1090/data", "/data")

# The optional status agent (agent/ in this repository) on the feeder computer.
AGENT_PORT = 30180
AGENT_PATH = "/status.json"

# readsb writes stats.json about once a second; older than this means readsb
# has stopped (or the clocks of feeder and Home Assistant are far apart).
STATS_MAX_AGE = 300  # seconds
# The agent rewrites its file every 30 s.
AGENT_MAX_AGE = 180  # seconds

# Host names of the networks readsb feeds → the name shown.
NETWORKS = {
    "adsb.fi": "adsb.fi",
    "adsb.lol": "adsb.lol",
    "adsbexchange.com": "ADS-B Exchange",
    "airplanes.live": "airplanes.live",
    "adsb.one": "ADSB One",
    "planespotters.net": "Planespotters",
    "theairtraffic.com": "TheAirTraffic",
    "hpradar.com": "HPRadar",
    "flyitalyadsb.com": "Fly Italy ADSB",
    "avdelphi.com": "AVDelphi",
    "radarplane.com": "RadarPlane",
    "skyfeed": "SkyFeed",
}


def network_name(host: str) -> str:
    """The network a connector host belongs to, or the host itself."""
    host = host.lower()
    return next((name for key, name in NETWORKS.items() if key in host), host)
