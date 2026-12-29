# Changelog

## Unreleased

### Changed

- In the HACS default catalog since 2026-12-29 (hacs/default#16565): search
  *ADS-B Feeder* there, no custom repository needed. README install steps
  and badge updated.

## v0.1.2 — 2026-12-29

### Fixed

- *Reconfigure* accepts a new address. It refused every one with "That
  address belongs to a different feeder"; now only an address another
  entry already uses is refused. Entities, device and history stay.

### Under the hood

- Entity and device IDs come from the config entry instead of the address
  (config entry version 2). Existing entries are migrated at the first
  start and keep their entity IDs and history; going back to v0.1.x
  afterwards needs the feeder removed and added again.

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
