# ADS-B Feeder for Home Assistant

[![Validate](https://github.com/Boisti13/ha-adsb-feeder/actions/workflows/validate.yml/badge.svg)](https://github.com/Boisti13/ha-adsb-feeder/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/Boisti13/ha-adsb-feeder?include_prereleases&sort=semver)](https://github.com/Boisti13/ha-adsb-feeder/releases)
[![HACS: custom](https://img.shields.io/badge/HACS-custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![License: MIT](https://img.shields.io/github/license/Boisti13/ha-adsb-feeder)](LICENSE)

A Home Assistant integration for your **ADS-B receiver**: any feeder that
runs [readsb](https://github.com/wiedehopf/readsb) with
[tar1090](https://github.com/wiedehopf/tar1090), whether installed by hand,
with wiedehopf's scripts, ADSB.im or the Ultrafeeder container. It shows how
well the receiver hears aircraft, whether each feed to the aggregators
(adsb.fi, adsb.lol, ADS-B Exchange, …) is up, whether MLAT runs, and how
the computer under it is doing — all as one device.

## Highlights

- **Works with any readsb feeder**: enter the address of its map; the
  integration finds readsb's statistics by itself
  (`/tar1090/data/` or `/data/`). Nothing to install for the basics.
- **Reception**: messages per second, aircraft (with position, by MLAT),
  maximum range, signal, peak signal, noise, strong signals, gain
- **Feeds**: one connectivity sensor per aggregator readsb sends to, read
  from readsb's own connection status
- **One problem sensor** that says what is wrong: readsb stopped, no
  messages, a feed down, MLAT stopped, stick missing, under-voltage, …
- **Optional agent** on the feeder (one small Python file, no
  dependencies) adds what readsb doesn't know: **MLAT per network**, the
  **SDR stick**, **CPU temperature and load, memory, disk, Wi-Fi signal,
  last boot**, the Raspberry Pi's **under-voltage and throttling** flags, and
  whether adsb.fi and adsb.lol **see your feed and MLAT**
- **Local only**: reads the feeder on your network. Reconfigure, poll
  interval option, diagnostics. English and German.

## Install

| Step | |
|---|---|
| 1 | HACS → ⋮ → *Custom repositories* → `https://github.com/Boisti13/ha-adsb-feeder`, type *Integration* |
| 2 | Download **ADS-B Feeder**, restart Home Assistant |
| 3 | *Settings → Devices & services → Add integration → ADS-B Feeder* |
| 4 | Enter the feeder's address, e.g. `192.168.1.50`, `feeder.local:8080` or the map's URL |

Needs Home Assistant 2025.8 or later. A feeder can be added once per
readsb.

### The agent (optional)

On the feeder computer (Debian, Raspberry Pi OS, Ubuntu; Python 3.9+, systemd):

```bash
curl -fsSL https://raw.githubusercontent.com/Boisti13/ha-adsb-feeder/main/agent/install.sh | sudo bash
```

It runs as the service `adsb-feeder-agent` (a throwaway system user, read-only
system) and answers on **port 30180** at `/status.json`; the integration
picks it up by itself within a poll, no reconfiguring. Remove it with
`sudo bash install.sh --remove`.

| Setting (`/etc/default/adsb-feeder-agent`) | Default | What |
|---|---|---|
| `AGENT_PORT` | `30180` | port to answer on |
| `AGENT_BIND` | all addresses | address to listen on |
| `AGENT_REMOTE` | `1` | `0`: don't ask adsb.fi and adsb.lol (every 5 minutes) whether they see the feed |

It finds readsb and mlat-client through their processes, so it also works
when they run in Docker on the same machine. The agent sends nothing
anywhere except those two questions to adsb.fi's and adsb.lol's public
"am I feeding" pages, which see your public address anyway.

## Entities

One device per feeder, named after its host name.

| Entity | Type | What |
|---|---|---|
| Messages | sensor | valid messages per second, last minute |
| Aircraft, Aircraft with position, MLAT aircraft | sensor | what readsb knows right now |
| Maximum range | sensor | furthest position in the last minute, km |
| Signal, Peak signal, Noise | sensor | dBFS, last minute |
| Strong signals | sensor | share of messages above −3 dBFS, % (high: lower the gain) |
| Gain | sensor (diagnostic) | dB |
| Receiving | binary sensor (running) | messages coming in |
| Problem | binary sensor (problem) | on when anything is wrong; attribute `problems` lists what |
| Feed adsb.fi, Feed adsb.lol, … | binary sensor (connectivity) | one per aggregator in readsb's settings; with the agent also bytes per second and whether the network sees the feed |
| **With the agent** | | |
| MLAT adsb.fi, … | binary sensor (running) | one per mlat-client |
| SDR stick | binary sensor (plug, diagnostic) | an RTL-SDR stick is plugged in |
| CPU temperature, CPU usage, Memory usage | sensor | °C, %, % |
| Disk usage, Wi-Fi signal | sensor (diagnostic) | %, dBm |
| Last boot | sensor (diagnostic) | when the computer started |
| Under-voltage, Throttled | binary sensor (problem) | Raspberry Pi only; attribute `since_boot` |

While readsb's statistics are older than 5 minutes its sensors are
*unavailable*; while the agent is silent for 3 minutes, its sensors are.

## Example

Tell me when the feeder has a problem for 10 minutes:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.feeder_problem
    to: "on"
    for: "00:10:00"
actions:
  - action: notify.notify
    data:
      message: >
        ADS-B feeder: {{ state_attr('binary_sensor.feeder_problem', 'problems') | join(', ') }}
```

## How it works

Every 30 seconds (option: 10–600) the integration reads readsb's
`stats.json` (required), `receiver.json` and `stats.prom` from the address
found at setup, and the agent's `/status.json` on port 30180 of the same
host. Feeds come from `stats.prom`'s `readsb_net_connector_status` (seconds
connected, 0 = down).

## Layout

| Path | What |
|---|---|
| `custom_components/adsb_feeder/` | the integration |
| `agent/` | the agent (`adsb_feeder_agent.py`), its systemd unit and installer |
| `tests/` | pytest with `pytest-homeassistant-custom-component`, recorded readsb files and agent document |
| `.github/workflows/validate.yml` | hassfest, HACS, ruff, tests on the newest and the oldest supported Home Assistant |

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -q
python3 agent/adsb_feeder_agent.py --once --no-remote --state /tmp/mlat.json   # the agent's document on this machine
```
