# ha-adsb-feeder — working rules

Home Assistant custom integration (domain `adsb_feeder`) for **any**
readsb/tar1090 ADS-B feeder, plus an optional agent (`agent/`) that runs on
the feeder computer. It must not depend on anything of the owner's own
setup (ramstein-movements, the `feeder/` scripts there): only readsb's
standard files and the agent's document.

- **Public repo (MIT).** No real addresses, positions, UUIDs or MLAT names
  in code, tests or docs (tests use 192.168.1.50 and a made-up position).
  Where the owner's feeders sit is in `claude-setup/homelab.md`.
- Branches: `main` (releases) and `dev` (work). Push to `dev`. Releases
  (tag + GitHub release, version in `manifest.json`, the agent's `VERSION`
  and CHANGELOG) only when the owner asks; the Marketplace catalog PR
  (hacs/default) too.
- **Agent document**: `schema` 1. Add fields freely; a change that breaks
  old integrations raises `schema` and the integration handles both. The
  agent stays stdlib-only, Python 3.9+, and never sends data anywhere but
  adsb.fi's/adsb.lol's "am I feeding" pages (switchable off).
- **Checks before pushing**, in the dev box venv `~/.venvs/sprout-track-ha`:
  `ruff check .`, `ruff format --check .`, `python -m pytest -q`; also
  `~/.venvs/sprout-track-ha-min/bin/python -m pytest -q` (HA 2025.8,
  `hacs.json`) and `shellcheck -S warning agent/install.sh`. GitHub runs
  the same plus hassfest and HACS (`validate.yml`).
- **Screenshots only from made-up data** (`scripts/fake_feeder.py`, README
  *Screenshots*), never from a real feeder or the owner's Home Assistant;
  the test Home Assistant to use is in `homelab.md`. Look at every PNG
  before committing; keep `examples/dashboard-view.yaml` and the
  screenshots in step.
- Entities: `has_entity_name`, translation keys, English and German in
  `translations/`. A new entity gets a translation, an icon in
  `icons.json` and a test.
- README and CHANGELOG follow the owner's house style (badges, highlights,
  tables; `## vX.Y.Z — date`, Added / Changed / Fixed / Under the hood,
  *Unreleased* on top); update both with every user-visible change.
- Commits carry the `Co-Authored-By: Claude` trailer (own repo).
