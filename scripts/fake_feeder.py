#!/usr/bin/env python3
"""Fake readsb feeder and agent with made-up, slowly changing values.

For README screenshots and trying the integration without a receiver: serves
the test fixtures (tests/fixtures) with fresh times and wandering values on
127.0.0.1:8090 (readsb's files under /tar1090/data/) and 127.0.0.1:30180
(the agent). Add the integration with the address 127.0.0.1:8090.

  python3 scripts/fake_feeder.py                 normal pace
  FAKE_SPEED=6 python3 scripts/fake_feeder.py    values change 6x faster
  FAKE_BIND=0.0.0.0 python3 scripts/fake_feeder.py   reachable from other machines
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import random
import threading
import time

D = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
STATS, AGENT, RECV, PROM = (
    json.loads((D / "stats.json").read_text()),
    json.loads((D / "agent.json").read_text()),
    (D / "receiver.json").read_text(),
    (D / "stats.prom").read_text(),
)
SPEED = float(os.environ.get("FAKE_SPEED", "1"))


def wave(period, phase=0.0):
    period = period / SPEED
    return math.sin(2 * math.pi * time.time() / period + phase)


def stats():
    now = time.time()
    s = json.loads(json.dumps(STATS))
    rate = 820 + 120 * wave(1800) + random.uniform(-25, 25)
    pos = int(62 + 9 * wave(1800) + random.uniform(-2, 2))
    nopos = int(6 + 2 * wave(900, 1))
    s["now"] = now
    s["aircraft_with_pos"] = pos
    s["aircraft_without_pos"] = nopos
    s["aircraft_count_by_type"]["mlat"] = int(3 + 2 * wave(600, 2) + 0.5)
    m = s["last1min"]
    m["start"] = now - 60
    m["end"] = now
    m["messages_valid"] = int(rate * 60)
    m["max_distance"] = int((330 + 25 * wave(2400, 0.5) + random.uniform(-8, 8)) * 1000)
    m["local"]["signal"] = round(-11.5 + 0.8 * wave(1200), 1)
    m["local"]["noise"] = round(-24.0 + 0.4 * wave(700), 1)
    return s


BOOT = time.time() - 16 * 3600  # made-up boot time; uptime grows with the clock


def agent():
    a = json.loads(json.dumps(AGENT))
    now = time.time()
    a["t"] = now
    a["remote"]["t"] = now - 60
    h = a["host"]
    h["uptime_s"] = int(now - BOOT)
    h["cpu_temp_c"] = round(41 + 3 * wave(1500) + random.uniform(-0.4, 0.4), 1)
    h["cpu_pct"] = round(9 + 3 * wave(500) + random.uniform(-1, 1), 1)
    h["wifi_dbm"] = float(round(-62 + 3 * wave(2000)))
    return a


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        p = self.path.split("?")[0]
        if p.endswith("/stats.json"):
            body, ct = json.dumps(stats()), "application/json"
        elif p.endswith("/receiver.json"):
            body, ct = RECV, "application/json"
        elif p.endswith("/stats.prom"):
            body, ct = PROM, "text/plain"
        elif p in ("/status.json", "/"):
            body, ct = json.dumps(agent()), "application/json"
        else:
            self.send_error(404)
            return
        b = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


for port in (8090, 30180):
    bind = os.environ.get("FAKE_BIND", "127.0.0.1")
    threading.Thread(target=ThreadingHTTPServer((bind, port), H).serve_forever, daemon=True).start()
while True:
    time.sleep(3600)
