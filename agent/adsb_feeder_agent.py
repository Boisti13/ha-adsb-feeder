#!/usr/bin/env python3
"""ADS-B feeder agent: what readsb's own files don't say, for the ADS-B Feeder integration.

Runs on the feeder computer (Python 3.9+, standard library only) and serves
one JSON document at http://<feeder>:30180/status.json. It works with any
readsb/dump1090 feeder, installed directly or in Docker (Ultrafeeder):

* host: CPU temperature and usage, load, memory, disk, Wi-Fi signal, uptime,
  and on a Raspberry Pi its under-voltage/throttling flags (vcgencmd);
* stick: whether an SDR receiver is on USB (RTL-SDR, Airspy, SDRplay, HackRF);
* mlat: every running mlat-client, by the server it talks to; one that ran
  before and is gone is reported as "stopped";
* feeds: readsb's --net-connector targets and the bytes sent to each
  (systemd installs only: in Docker the connections are in the container);
* remote: what adsb.fi and adsb.lol report for this public address, every
  5 minutes, only if the feeder feeds them (--no-remote turns it off).

It never reports feeder UUIDs, the public address or the receiver position.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request

VERSION = "0.1.0"
SCHEMA = 1
DEFAULT_PORT = 30180
REMOTE_EVERY = 300  # s between questions to the networks' APIs
UA = f"adsb-feeder-agent/{VERSION}"

# USB IDs of SDR receivers (vendor, product); None = any product of the vendor
SDRS = {
    ("0bda", "2832"),  # RTL2832U (FlightAware Pro Stick and most dongles)
    ("0bda", "2838"),  # RTL2838
    ("1d50", "60a1"),  # Airspy
    ("1d50", "6089"),  # HackRF
    ("1df7", None),  # SDRplay
}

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
    host = host.lower()
    return next((name for key, name in NETWORKS.items() if key in host), host)


def read(path: str) -> str | None:
    try:
        return Path(path).read_text()
    except OSError:
        return None


def processes() -> list[list[str]]:
    """Command lines of all processes (also those in containers)."""
    out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            raw = (d / "cmdline").read_bytes()
        except OSError:
            continue
        if raw:
            out.append([a.decode(errors="replace") for a in raw.rstrip(b"\0").split(b"\0")])
    return out


def option(args: list[str], name: str) -> list[str]:
    """Values of --name x and --name=x."""
    vals = []
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            vals.append(args[i + 1])
        elif a.startswith(name + "="):
            vals.append(a.split("=", 1)[1])
    return vals


# --- host -----------------------------------------------------------------


class Cpu:
    """CPU usage between two samples of /proc/stat."""

    def __init__(self) -> None:
        self.prev: tuple[int, int] | None = None

    def sample(self) -> float | None:
        line = (read("/proc/stat") or "").split("\n", 1)[0].split()
        if len(line) < 5 or line[0] != "cpu":
            return None
        vals = [int(v) for v in line[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        prev, self.prev = self.prev, (idle, total)
        if not prev or total <= prev[1]:
            return None
        return round(100 * (1 - (idle - prev[0]) / (total - prev[1])), 1)


def cpu_temp() -> float | None:
    for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        kind = (read(str(zone / "type")) or "").strip()
        temp = read(str(zone / "temp"))
        if temp and kind in ("cpu-thermal", "x86_pkg_temp", "soc_thermal", "cpu_thermal", ""):
            return round(int(temp) / 1000, 1)
    temp = read("/sys/class/thermal/thermal_zone0/temp")
    return round(int(temp) / 1000, 1) if temp else None


def memory_used() -> float | None:
    info = {}
    for line in (read("/proc/meminfo") or "").splitlines():
        k, _, v = line.partition(":")
        info[k] = int(v.split()[0]) if v.split() else 0
    total, avail = info.get("MemTotal"), info.get("MemAvailable")
    return round(100 * (1 - avail / total), 1) if total and avail is not None else None


def disk_used(path: str = "/") -> float | None:
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    return round(100 * (1 - free / total), 1) if total else None


def wifi_dbm() -> float | None:
    for line in (read("/proc/net/wireless") or "").splitlines()[2:]:
        parts = line.split()
        if len(parts) >= 4:
            try:
                return float(parts[3].rstrip("."))
            except ValueError:
                continue
    return None


def throttled() -> int | None:
    """Raspberry Pi: vcgencmd get_throttled → the flags as a number."""
    exe = shutil.which("vcgencmd") or (
        "/usr/bin/vcgencmd" if Path("/usr/bin/vcgencmd").exists() else None
    )
    if not exe:
        return None
    try:
        r = subprocess.run(
            [exe, "get_throttled"], check=False, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"throttled=(0x[0-9a-fA-F]+)", r.stdout)
    return int(m.group(1), 16) if m else None


def host(cpu: Cpu) -> dict:
    uptime = (read("/proc/uptime") or "0").split()[0]
    load = (read("/proc/loadavg") or "").split()
    out = {
        "cpu_temp_c": cpu_temp(),
        "cpu_pct": cpu.sample(),
        "load_1": float(load[0]) if load else None,
        "mem_used_pct": memory_used(),
        "disk_used_pct": disk_used(),
        "uptime_s": round(float(uptime)),
        "wifi_dbm": wifi_dbm(),
    }
    flags = throttled()
    if flags is not None:
        out["throttled"] = flags
    return {k: v for k, v in out.items() if v is not None}


def stick_present() -> bool | None:
    devices = Path("/sys/bus/usb/devices")
    if not devices.exists():
        return None
    for d in devices.iterdir():
        vendor = (read(str(d / "idVendor")) or "").strip()
        product = (read(str(d / "idProduct")) or "").strip()
        if (vendor, product) in SDRS or (vendor, None) in SDRS:
            return True
    return False


# --- feeds and MLAT ---------------------------------------------------------


def connectors(procs: list[list[str]]) -> list[tuple[str, int]]:
    """Readsb's --net-connector host,port,... targets."""
    out = []
    for args in procs:
        if not args or not os.path.basename(args[0]).startswith(("readsb", "dump1090")):
            continue
        for value in option(args, "--net-connector"):
            parts = value.split(",")
            if len(parts) >= 2 and parts[1].isdigit():
                out.append((parts[0], int(parts[1])))
    return list(dict.fromkeys(out))


def acked_bytes() -> dict[tuple[str, int], int]:
    """Established TCP connections of this network namespace → bytes acknowledged."""
    try:
        r = subprocess.run(
            ["ss", "-tniH", "state", "established"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    out: dict[tuple[str, int], int] = {}
    peer = None
    for line in r.stdout.splitlines():
        if not line.startswith((" ", "\t")):
            parts = line.split()
            if len(parts) >= 4:
                h, _, p = parts[3].rpartition(":")
                peer = (h.strip("[]"), int(p)) if p.isdigit() else None
            continue
        if peer:
            m = re.search(r"bytes_acked:(\d+)", line)
            out[peer] = out.get(peer, 0) + (int(m.group(1)) if m else 0)
    return out


def resolve(h: str, port: int) -> set[str]:
    try:
        return {a[4][0] for a in socket.getaddrinfo(h, port, proto=socket.IPPROTO_TCP)}
    except OSError:
        return set()


def mlat_clients(procs: list[list[str]]) -> dict[str, str]:
    """Running mlat-clients: network → server."""
    out = {}
    for args in procs:
        if not any("mlat-client" in os.path.basename(a) for a in args[:3]):
            continue
        for server in option(args, "--server"):
            out[network_name(server.rsplit(":", 1)[0])] = server
    return out


def fetch_json(url: str) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
            return data if isinstance(data, dict) else None
    except Exception:  # offline, API down: unknown
        return None


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def remote(networks: set[str]) -> dict:
    """What adsb.fi and adsb.lol see from this public address (no IDs kept)."""
    out = {}
    if "adsb.fi" in networks:
        fi = fetch_json("https://api.adsb.fi/v1/myip")
        if fi is not None:
            beast = fi.get("beast") or []
            out["adsb.fi"] = {
                "feeding": bool(beast),
                "messages_per_s": sum(_f(b.get("messageRate")) or 0 for b in beast)
                if beast
                else None,
                "mlat": bool(fi.get("mlat")),
            }
    if "adsb.lol" in networks:
        lol = fetch_json("https://api.adsb.lol/0/me")
        if lol is not None:
            clients = lol.get("clients") or {}
            beast = clients.get("beast") or []
            out["adsb.lol"] = {
                "feeding": bool(beast),
                "messages_per_s": sum(_f(b.get("messages_per_second")) or 0 for b in beast)
                if beast
                else None,
                "mlat": bool(clients.get("mlat")),
            }
    return out


# --- the document -------------------------------------------------------------


class Agent:
    def __init__(self, state_file: str, ask_remote: bool) -> None:
        self.cpu = Cpu()
        self.state_file = Path(state_file)
        self.ask_remote = ask_remote
        self.seen_mlat: dict[str, str] = self._load()
        self.prev_bytes: dict[str, tuple[float, int]] = {}
        self.addrs: dict[str, tuple[float, set[str]]] = {}
        self.remote: dict = {}
        self.remote_t = 0.0
        self.doc: dict = {}
        self.lock = threading.Lock()

    def _load(self) -> dict[str, str]:
        try:
            data = json.loads(self.state_file.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps(self.seen_mlat))
        except OSError:
            pass

    def feeds(self, procs: list[list[str]], now: float) -> list[dict]:
        acked = acked_bytes()
        out = []
        for h, port in connectors(procs):
            name = network_name(h)
            t, ips = self.addrs.get(h, (0.0, set()))
            if now - t > 600 or not ips:
                ips = resolve(h, port) or ips
                self.addrs[h] = (now, ips)
            conns = [v for (ip, p), v in acked.items() if p == port and ip in ips]
            rate = None
            if conns:
                total = sum(conns)
                t0, b0 = self.prev_bytes.get(h, (now, -1))
                if 0 <= b0 <= total and now > t0:
                    rate = round((total - b0) / (now - t0))
                self.prev_bytes[h] = (now, total)
            else:
                self.prev_bytes.pop(h, None)
            # In Docker the connection lives in the container's network: unknown here
            out.append(
                {
                    "network": name,
                    "host": h,
                    "port": port,
                    "connected": bool(conns) if acked else None,
                    "bytes_per_s": rate,
                }
            )
        return out

    def mlat(self, procs: list[list[str]]) -> list[dict]:
        running = mlat_clients(procs)
        if any(n not in self.seen_mlat for n in running):
            self.seen_mlat.update(running)
            self._save()
        return [
            {"network": n, "server": s, "state": "active" if n in running else "stopped"}
            for n, s in sorted(self.seen_mlat.items())
        ]

    def update(self) -> None:
        now = time.time()
        procs = processes()
        feeds = self.feeds(procs, now)
        mlat = self.mlat(procs)
        if self.ask_remote and now - self.remote_t >= REMOTE_EVERY:
            self.remote_t = now
            nets = {f["network"] for f in feeds} | {m["network"] for m in mlat}
            self.remote = {"t": now, "networks": remote(nets)}
        doc = {
            "schema": SCHEMA,
            "agent": VERSION,
            "t": now,
            "host_name": socket.gethostname(),
            "stick": stick_present(),
            "decoder_running": any(
                a and os.path.basename(a[0]).startswith(("readsb", "dump1090")) for a in procs
            ),
            "host": host(self.cpu),
            "feeds": feeds,
            "mlat": mlat,
            "remote": self.remote,
        }
        with self.lock:
            self.doc = doc

    def forget_mlat(self) -> None:
        self.seen_mlat = {}
        self._save()


def serve(agent: Agent, bind: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.split("?")[0] not in ("/", "/status.json"):
                self.send_error(404)
                return
            with agent.lock:
                body = json.dumps(agent.doc, separators=(",", ":")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer((bind, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--bind",
        default=os.environ.get("AGENT_BIND", ""),
        help="address to listen on (default: all)",
    )
    ap.add_argument("--port", type=int, default=int(os.environ.get("AGENT_PORT", DEFAULT_PORT)))
    ap.add_argument("--every", type=float, default=30, help="seconds between updates")
    ap.add_argument(
        "--state", default="/var/lib/adsb-feeder-agent/mlat.json", help="MLAT clients seen"
    )
    ap.add_argument(
        "--no-remote", action="store_true", help="don't ask adsb.fi/adsb.lol about this feeder"
    )
    ap.add_argument("--once", action="store_true", help="print one document and exit")
    ap.add_argument(
        "--forget-mlat", action="store_true", help="forget MLAT clients that are gone, then exit"
    )
    a = ap.parse_args()
    agent = Agent(
        a.state, ask_remote=not a.no_remote and os.environ.get("AGENT_REMOTE", "1") != "0"
    )
    if a.forget_mlat:
        agent.forget_mlat()
        return
    if a.once:
        agent.update()
        time.sleep(1)
        agent.update()  # a second sample for CPU usage and data rates
        print(json.dumps(agent.doc, indent=1))
        return
    serve(agent, a.bind, a.port)
    while True:
        started = time.time()
        try:
            agent.update()
        except Exception as e:  # keep serving; the document's "t" shows its age
            print(f"agent: {e}", flush=True)
        time.sleep(max(1.0, a.every - (time.time() - started)))


if __name__ == "__main__":
    main()
