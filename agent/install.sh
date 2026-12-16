#!/usr/bin/env bash
# Install or update the ADS-B feeder agent on a feeder computer (as root).
#   sudo bash install.sh              from a clone of the repository
#   curl -fsSL https://raw.githubusercontent.com/Boisti13/ha-adsb-feeder/main/agent/install.sh | sudo bash
# Settings (optional) in /etc/default/adsb-feeder-agent:
#   AGENT_PORT=30180   AGENT_BIND=   AGENT_REMOTE=1 (0: don't ask adsb.fi/adsb.lol)
# Remove: sudo bash install.sh --remove
set -euo pipefail
REPO=https://raw.githubusercontent.com/Boisti13/ha-adsb-feeder/${AGENT_REF:-main}/agent
DIR=/usr/local/lib/adsb-feeder-agent
UNIT=/etc/systemd/system/adsb-feeder-agent.service
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }

if [ "${1:-}" = --remove ]; then
  systemctl disable --now adsb-feeder-agent 2>/dev/null || true
  rm -rf "$DIR" "$UNIT" /var/lib/adsb-feeder-agent /var/lib/private/adsb-feeder-agent
  systemctl daemon-reload
  echo "removed (settings in /etc/default/adsb-feeder-agent kept, if any)"
  exit 0
fi

command -v python3 >/dev/null || { echo "python3 is needed"; exit 1; }
here=$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" 2>/dev/null && pwd || true)
mkdir -p "$DIR"
if [ -n "$here" ] && [ -f "$here/adsb_feeder_agent.py" ] && [ -f "$here/adsb-feeder-agent.service" ]; then
  install -m 644 "$here/adsb_feeder_agent.py" "$DIR/adsb_feeder_agent.py"
  install -m 644 "$here/adsb-feeder-agent.service" "$UNIT"
else
  curl -fsSL "$REPO/adsb_feeder_agent.py" -o "$DIR/adsb_feeder_agent.py"
  curl -fsSL "$REPO/adsb-feeder-agent.service" -o "$UNIT"
fi
systemctl daemon-reload
systemctl enable adsb-feeder-agent >/dev/null 2>&1
systemctl restart adsb-feeder-agent
sleep 3
port=$(sed -n 's/^AGENT_PORT=//p' /etc/default/adsb-feeder-agent 2>/dev/null || true)
echo "adsb-feeder-agent: $(systemctl is-active adsb-feeder-agent), http://$(hostname -I | awk '{print $1}'):${port:-30180}/status.json"
