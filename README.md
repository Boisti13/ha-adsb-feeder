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

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dashboard-dark.png">
  <img alt="A dashboard view with the integration's entities: reception, feeds, MLAT, the Raspberry Pi and history" src="docs/screenshots/dashboard.png">
</picture>

*The [example view](examples/dashboard-view.yaml), built from Home Assistant's own cards. All values in the screenshots are made up.*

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
- **Optional [agent](#the-agent-optional)** on the feeder (one small Python file, no
  dependencies) adds what readsb doesn't know: **MLAT per network**, the
  **SDR stick**, **CPU temperature and load, memory, disk, Wi-Fi signal,
  last boot**, the Raspberry Pi's **under-voltage and throttling** flags, and
  whether adsb.fi and adsb.lol **see your feed and MLAT**
- **Local only**: reads the feeder on your network. Poll interval option,
  diagnostics. English and German.
- **Feeder got a new address?** *Reconfigure* on the integration's page takes
  it; entities and history stay.

## Install

| Step | |
|---|---|
| 1 | HACS → ⋮ → *Custom repositories* → `https://github.com/Boisti13/ha-adsb-feeder`, type *Integration* |
| 2 | Download **ADS-B Feeder**, restart Home Assistant |
| 3 | *Settings → Devices & services → Add integration → ADS-B Feeder* |
| 4 | Enter the feeder's address, e.g. `192.168.1.50`, `feeder.local:8080` or the map's URL |

Needs Home Assistant 2025.8 or later. A feeder can be added once per
readsb.

<img alt="The integration page with one feeder" src="docs/screenshots/integration.png" width="640">

## The agent (optional)

readsb knows what it receives and where it sends it, but not how MLAT is
doing, whether the stick is still on USB, or how the computer under it is
coping. The **agent** is a small program on the feeder computer that answers
those questions for the integration. It is **optional**: without it you get
the reception, feed and *Problem* entities; with it you also get the
entities marked *with the agent* in [Entities](#entities).

| | |
|---|---|
| What | one Python file, [`agent/adsb_feeder_agent.py`](agent/adsb_feeder_agent.py), standard library only |
| Runs as | systemd service `adsb-feeder-agent`, a throwaway system user (`DynamicUser`), read-only file system, group `video` for `vcgencmd` |
| Answers | `http://<feeder>:30180/status.json`, refreshed every 30 s |
| Needs | Linux with systemd, Python 3.9 or later (Raspberry Pi OS, Debian, Ubuntu, DietPi, ADSB.im images) |
| Uses | about 25 MB RAM and well under 1 % CPU on a Pi Zero 2 W |
| Found by | the integration, on port 30180 of the feeder's host, by itself: no setup step, no reconfigure; installed later, its entities appear within a poll |

### Install

On the feeder computer:

```bash
curl -fsSL https://raw.githubusercontent.com/Boisti13/ha-adsb-feeder/main/agent/install.sh | sudo bash
```

or from a clone of this repository: `sudo bash agent/install.sh`. The
installer copies the agent to `/usr/local/lib/adsb-feeder-agent/`, the unit
to `/etc/systemd/system/adsb-feeder-agent.service`, starts it and prints its
address. Check it:

```bash
systemctl status adsb-feeder-agent
curl -s http://localhost:30180/status.json | python3 -m json.tool
```

| Task | Command |
|---|---|
| Update | run the install command again (it replaces both files and restarts the service) |
| Install a fixed version | `curl -fsSL https://raw.githubusercontent.com/Boisti13/ha-adsb-feeder/v0.1.0/agent/install.sh \| sudo AGENT_REF=v0.1.0 bash` |
| Remove | `sudo bash install.sh --remove` (or the curl line with `bash -s -- --remove`); keeps `/etc/default/adsb-feeder-agent` |
| Log | `journalctl -u adsb-feeder-agent` |
| See the document once, without the service | `python3 adsb_feeder_agent.py --once` |

### Settings

Optional, in `/etc/default/adsb-feeder-agent`, then `sudo systemctl restart adsb-feeder-agent`:

| Setting | Default | What |
|---|---|---|
| `AGENT_PORT` | `30180` | port to answer on. Change it in Home Assistant too: the integration looks on 30180 only |
| `AGENT_BIND` | all addresses | address to listen on, e.g. the LAN address only |
| `AGENT_REMOTE` | `1` | `0`: don't ask adsb.fi and adsb.lol whether they see the feed |

Command-line options (for `--once` runs, or a `systemctl edit
adsb-feeder-agent` override of `ExecStart`): `--every SECONDS` (default 30),
`--state FILE` (where the MLAT clients seen are kept), `--no-remote`,
`--forget-mlat` (forget MLAT clients that no longer run, then exit).

### What it reports

| Part | How it is found |
|---|---|
| CPU temperature | `/sys/class/thermal` (the CPU or SoC zone) |
| CPU usage, load, memory, disk, uptime | `/proc/stat`, `/proc/loadavg`, `/proc/meminfo`, the root file system, `/proc/uptime` |
| Wi-Fi signal | `/proc/net/wireless` (absent on wired feeders) |
| Under-voltage, throttling | `vcgencmd get_throttled`, Raspberry Pi only: *now* and *since boot* |
| SDR stick | USB IDs in `/sys/bus/usb/devices`: RTL2832U/RTL2838 (FlightAware sticks and most dongles), Airspy, HackRF, SDRplay |
| readsb running | its process (`readsb` or `dump1090`) |
| Feeds | readsb's `--net-connector` targets, from its command line; bytes sent per second from the kernel's TCP counters (`ss`) |
| MLAT | every running `mlat-client`, named by its `--server`. Clients seen once are remembered (in `/var/lib/adsb-feeder-agent/`), so one that stops is reported as *stopped* instead of vanishing |
| Seen by the networks | every 5 minutes, only for networks it feeds: adsb.fi's `api.adsb.fi/v1/myip` and adsb.lol's `api.adsb.lol/0/me` — does the network get data (and how many messages per second) and MLAT from this public address |

Networks are named from their host names: adsb.fi, adsb.lol, ADS-B
Exchange, airplanes.live, ADSB One, Planespotters, TheAirTraffic, HPRadar,
Fly Italy ADSB, AVDelphi, RadarPlane, SkyFeed; any other shows its host name.

### Privacy and security

- The agent **sends nothing anywhere** except the two "am I feeding"
  questions above, which go to networks you already feed and which see your
  public address anyway. `AGENT_REMOTE=0` turns them off.
- Its document holds **no position, no feeder UUID, no MLAT name and no
  public address**; only the host name and the numbers above.
- It only reads: no commands, no settings, no login. Anyone who can reach
  port 30180 can read the document, so keep it on your home network (don't
  forward the port); with a firewall on the feeder, allow 30180/tcp from
  Home Assistant, or set `AGENT_BIND`.
- Two feeders behind the same router share a public address: the networks'
  answer then covers both.

### Docker (Ultrafeeder and similar)

Install the agent on the **host**, not in a container. It finds readsb and
mlat-client through the host's process list, so host health, stick, MLAT
and the network checks work the same. The **feed connections** live inside
the container's network, though, so with Docker's default network the feed
entities come from readsb's `stats.prom` only (up or down, no bytes per
second). The integration reads readsb's files from `/data/` there by itself.

### When something is missing

| Symptom | Cause |
|---|---|
| No host entities at all | agent not reachable: `curl http://<feeder>:30180/status.json` from another machine; firewall, `AGENT_BIND`, or another port |
| *Status agent silent* in *Problem* | the agent answered before and stopped (3 minutes): `systemctl status adsb-feeder-agent` |
| No under-voltage / throttled entities | not a Raspberry Pi, or `vcgencmd` missing (`sudo apt install libraspberrypi-bin`) |
| No Wi-Fi signal | wired feeder (normal) |
| *MLAT … stopped* for a network you dropped on purpose | `sudo /usr/bin/python3 /usr/local/lib/adsb-feeder-agent/adsb_feeder_agent.py --forget-mlat --state /var/lib/private/adsb-feeder-agent/mlat.json`, then restart the agent |
| No MLAT entities | no mlat-client runs (MLAT off, or not configured) |

### The document

`schema` changes only when a field changes meaning; new fields can appear at
any time. Fields that can't be read are left out (`host`) or `null`.

```json
{
  "schema": 1, "agent": "0.1.0", "t": 1797419498.9, "host_name": "feeder",
  "stick": true, "decoder_running": true,
  "host": {"cpu_temp_c": 38.6, "cpu_pct": 9.1, "load_1": 1.37, "mem_used_pct": 55.7,
           "disk_used_pct": 12.9, "uptime_s": 56056, "wifi_dbm": -71.0, "throttled": 0},
  "feeds": [{"network": "adsb.fi", "host": "feed.adsb.fi", "port": 30004,
             "connected": true, "bytes_per_s": 6120}],
  "mlat": [{"network": "adsb.fi", "server": "feed.adsb.fi:31090", "state": "active"}],
  "remote": {"t": 1797419468.9,
             "networks": {"adsb.fi": {"feeding": true, "messages_per_s": 224.0, "mlat": true}}}
}
```

`throttled` is `vcgencmd get_throttled`'s number: bit 0 under-voltage now,
bit 2 throttled now, bit 16 under-voltage since boot, bit 18 throttled
since boot. `connected` is `null` where the connection can't be seen
(Docker).

## Entities

One device per feeder, named after its host name.

<img alt="The device page: device info and the sensors" src="docs/screenshots/device.png" width="425" align="right">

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
<br clear="right">

## Example

**A dashboard view**: [`examples/dashboard-view.yaml`](examples/dashboard-view.yaml)
is the view in the screenshot (Reception, Feeds, MLAT, Raspberry Pi,
History), with Home Assistant's built-in cards only. Open a dashboard →
*Edit* → ⋮ → *Raw configuration editor*, add it under `views:`, and replace
`feeder` in the entity IDs with your device's name.

**An automation**: tell me when the feeder has a problem for 10 minutes:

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
| `examples/dashboard-view.yaml` | the example dashboard view |
| `scripts/fake_feeder.py` | a made-up feeder and agent for screenshots and trying it out |
| `scripts/screenshots.js` | the README screenshots (Playwright) |
| `docs/screenshots/` | the README screenshots |
| `tests/` | pytest with `pytest-homeassistant-custom-component`, recorded readsb files and agent document |
| `.github/workflows/validate.yml` | hassfest, HACS, ruff, tests on the newest and the oldest supported Home Assistant |

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -q
python3 agent/adsb_feeder_agent.py --once --no-remote --state /tmp/mlat.json   # the agent's document on this machine
```

### Screenshots

Only from made-up data, never from a real feeder: run
`FAKE_SPEED=6 python3 scripts/fake_feeder.py` next to a test Home Assistant,
add the integration there with `127.0.0.1:8090`, put the example view on a
dashboard at `/dashboard-adsb/adsb` and let it collect history for a while,
then

```bash
HA_URL=http://… HA_TOKEN=<long-lived token> DEVICE_ID=<the feeder's device id> node scripts/screenshots.js
```
