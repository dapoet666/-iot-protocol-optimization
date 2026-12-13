#!/usr/bin/env python3
"""Quick CoAP gateway/server smoke test on local loopback; DOES NOT replace Mininet evidence.

Run from repo root: python3 coap/tests/smoke_local.py
Tests actual UDP gateway->CoAP server flow using standard-library Python only.
"""
import csv
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
COAP = ROOT / "coap"
RECORD = struct.Struct("!HIf")

def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def stop(proc):
    if proc is not None and proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)

def run(policy):
    with tempfile.TemporaryDirectory(prefix="coap_smoke_") as d:
        tmp = Path(d)
        server_port, gateway_port = free_port(), free_port()
        server = adapter = None
        handles = []
        try:
            server_log = (tmp / "server.out").open("w")
            handles.append(server_log)
            server = subprocess.Popen(
                [sys.executable, "-u", str(COAP / "coap_server.py"),
                 "--host", "127.0.0.1", "--port", str(server_port),
                 "--log", str(tmp / "server.csv")], stdout=server_log,
                stderr=subprocess.STDOUT, cwd=ROOT)
            time.sleep(.5)
            if server.poll() is not None:
                raise RuntimeError("Server startup failed; see server.out")
            gateway_log = (tmp / "adapter.out").open("w")
            handles.append(gateway_log)
            adapter = subprocess.Popen(
                [sys.executable, "-u", str(COAP / "coap_adapter.py"),
                 "--listen", f"127.0.0.1:{gateway_port}",
                 "--server", f"127.0.0.1:{server_port}",
                 "--policy", policy, "--duration", "4", "--drain", "2",
                 "--log", str(tmp / "adapter.csv")],
                stdout=gateway_log, stderr=subprocess.STDOUT, cwd=ROOT)
            time.sleep(.6)
            if adapter.poll() is not None:
                raise RuntimeError("Adapter startup failed; see adapter.out")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sensor:
                for seq in range(1, 6):
                    sensor.sendto(RECORD.pack(1, seq, 25.0),
                                  ("127.0.0.1", gateway_port))
                    time.sleep(.05)
            if adapter.wait(timeout=10) != 0:
                raise RuntimeError("Adapter exited nonzero")
            stop(server)
            with (tmp / "server.csv").open(newline="") as f:
                got = {(int(r["sid"]), int(r["seq"])) for r in csv.DictReader(f)}
            expected = {(1, i) for i in range(1, 6)}
            if got != expected:
                raise AssertionError(f"Unexpected delivery for {policy}: {got}; expected {expected}")
            print(f"PASS {policy}: {len(got)} records delivered and deduplicated on loopback")
        except Exception:
            for name in ("server.out", "adapter.out"):
                path = tmp / name
                if path.exists():
                    print(name, path.read_text(errors="replace")[-3000:], file=sys.stderr)
            raise
        finally:
            stop(adapter)
            stop(server)
            for h in handles:
                h.close()

if __name__ == "__main__":
    for policy in ("non", "con", "adaptive", "adaptive_batch"):
        run(policy)
