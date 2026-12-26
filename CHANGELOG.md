# Changelog

## v0.1.1 — 2026-12-26

### Under the hood

- Tests pin `habluetooth<10`: 10.0 renamed `util.recover_adapter`, which
  pytest-homeassistant-custom-component's Bluetooth fixture still patches
  (the weekly check on 2026-12-21 failed on it).

## v0.1.0 — 2026-12-16

### Added

- First version: Home Assistant integration for any readsb feeder (own
  install, ADSB.im, Ultrafeeder), set up in the UI by address.
- Reception sensors from `stats.json`, a connectivity sensor per feed from
  `stats.prom`, *Receiving* and a *Problem* sensor that lists what is wrong.
- Optional agent (`agent/`, stdlib Python, systemd): MLAT per network, SDR
  stick, CPU temperature and load, memory, disk, Wi-Fi, last boot, Raspberry
  Pi under-voltage and throttling, and whether adsb.fi / adsb.lol see the
  feed and MLAT.
- Reconfigure, poll interval option, diagnostics (position redacted),
  English and German.
- Example dashboard view (`examples/dashboard-view.yaml`), README
  screenshots, the agent documented in full.

### Under the hood

- `scripts/fake_feeder.py` (made-up feeder and agent) and
  `scripts/screenshots.js` for the README screenshots.
