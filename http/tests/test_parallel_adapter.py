"""Loopback smoke test: verifies the HTTP adapter, not Mininet performance."""
import csv
import json
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def free_port(kind):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

class AdapterTest(unittest.TestCase):
    def test_both_modes(self):
        for mode in ("keep-alive", "new"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                tcp, udp = free_port(socket.SOCK_STREAM), free_port(socket.SOCK_DGRAM)
                server = subprocess.Popen([sys.executable, str(ROOT/"http_server.py"),
                    "--host", "127.0.0.1", "--port", str(tcp), "--log", str(d/"receive.csv")],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                adapter = None
                try:
                    deadline = time.monotonic()+5
                    while True:
                        try:
                            with socket.create_connection(("127.0.0.1",tcp),timeout=.2):
                                break
                        except OSError:
                            if time.monotonic()>deadline: self.fail("server not ready")
                            time.sleep(.05)
                    adapter = subprocess.Popen([sys.executable,str(ROOT/"http_adapter.py"),
                        "--udp-host","127.0.0.1","--udp-port",str(udp),
                        "--server-host","127.0.0.1","--server-port",str(tcp),
                        "--mode",mode,"--workers","8","--log",str(d/"adapter.csv"),
                        "--ready-file",str(d/"ready")],
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    deadline=time.monotonic()+5
                    while not (d/"ready").exists():
                        if adapter.poll() is not None or time.monotonic()>deadline:
                            self.fail("adapter not ready")
                        time.sleep(.05)
                    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                        for seq in range(100):
                            sock.sendto(struct.pack("!HIf",1,seq,1.0),("127.0.0.1",udp))
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        with (d/"receive.csv").open() as f:
                            if len(list(csv.DictReader(f)))==100: break
                        time.sleep(.05)
                    adapter.terminate()
                    self.assertEqual(adapter.wait(timeout=15),0)
                    with (d/"receive.csv").open() as f:
                        keys={(int(x["sensor_id"]),int(x["seq"])) for x in csv.DictReader(f)}
                    self.assertEqual(keys,{(1,i) for i in range(100)})
                    st=json.loads((d/"adapter-summary.json").read_text())
                    self.assertEqual(st["udp_received"],100)
                    self.assertEqual(st["completed"],100)
                    self.assertEqual(st["queue_full"],0)
                    self.assertEqual(st["abandoned_at_cutoff"],0)
                    self.assertEqual(st["success"],100)
                finally:
                    for p in (adapter,server):
                        if p is not None and p.poll() is None:
                            p.kill()
                            p.wait()

if __name__=="__main__":
    unittest.main()
