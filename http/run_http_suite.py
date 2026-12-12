#!/usr/bin/env python3
"""Run real HTTP K1/K2 Mininet sweeps and verify sensor/server/PCAP evidence.

Run from repository root:
  sudo python3 http/run_http_suite.py --scenario K1 --repeats 1
  sudo python3 http/run_http_suite.py --scenario K2 --repeats 1
After smoke tests succeed, --repeats 10 for official experiments.
No synthetic data is generated.
"""
import argparse
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RUN_ONE = ROOT / "http" / "run_one.py"
ANALYZE = ROOT / "http" / "analyze.py"


def configurations(scenario, mode):
    modes = ("keep-alive", "new") if mode == "both" else (mode,)
    losses = (0, 5, 10, 20) if scenario == "K2" else (0,)
    for loss in losses:
        for connection in modes:
            yield loss, connection


def verify(folder, n_sensors, loss, mode, scenario, min_baseline_delivery):
    required = ("metadata.json", "receive.csv", "adapter.csv", "capture.pcap",
                "server.log", "adapter-process.log", "tcpdump.log",
                "adapter-summary.json", "qdisc_hg_end.txt", "qdisc_r1_end.txt")
    missing = [name for name in required if not (folder / name).is_file()]
    if missing:
        raise ValueError("Missing real evidence: " + ", ".join(missing))
    size = (folder / "capture.pcap").stat().st_size
    if size <= 24:
        raise ValueError("Missing or header-only PCAP")
    with (folder / "metadata.json").open(encoding="utf-8") as handle:
        config = json.load(handle)
    wan = config.get("wan", {})
    expected_rtt = 20 if config.get("scenario") == "K1" else 100
    if (wan.get("rtt_ms") != expected_rtt
            or wan.get("rate_limit") != "10mbit"
            or wan.get("qdisc_applied") is not True
            or config.get("jitter") is not True
            or config.get("scenario") != scenario
            or config.get("http_mode") != mode
            or wan.get("loss_percent_each_direction") != loss
            or config.get("adapter_variant") != "bounded_parallel_v3"
            or config.get("http_workers") != 8
            or config.get("http_queue_size") != 4096
            or config.get("receive_grace_seconds") != 2.0):
        raise ValueError("Invalid comparison configuration: expected 20/100ms RTT, "
                         "10mbit, WAN qdisc applied, sensor jitter enabled")
    for name in ("qdisc_hg_start.txt", "qdisc_r1_start.txt"):
        qdisc = folder / name
        if not qdisc.is_file() or not qdisc.read_text().strip():
            raise ValueError(f"Missing WAN kernel qdisc evidence: {name}")
    sensors = sorted(folder.glob("sensor_h*.csv"))
    if len(sensors) != n_sensors:
        raise ValueError(f"Expected {n_sensors} sensor CSV logs, got {len(sensors)}")
    sent = set()
    for log in sensors:
        with log.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = int(row["sensor_id"]), int(row["seq"])
                if key in sent:
                    raise ValueError(f"Duplicate sensor key {key}")
                sent.add(key)
    expected_sent = n_sensors * round(
        float(config["duration_seconds"]) / float(config["interval_seconds"])
    )
    if len(sent) != expected_sent:
        raise ValueError(f"Partial sensor log: expected {expected_sent} unique sends, got {len(sent)}")
    with (folder / "receive.csv").open(newline="", encoding="utf-8") as f:
        r = list(csv.DictReader(f))
    received = {(int(row["sensor_id"]), int(row["seq"])) for row in r}
    if not sent or not r:
        raise ValueError("Real sensor send or server receive log is empty")
    invalid = received - sent
    if invalid:
        raise ValueError(f"Unexpected server keys: {len(invalid)}")
    cutoff = int(config["measurement_cutoff_epoch_ns"])
    within = {(int(row["sensor_id"]), int(row["seq"])) for row in r
              if int(row["recv_epoch_ns"]) <= cutoff}
    diagnostics = json.loads((folder / "adapter-summary.json").read_text())
    if diagnostics["started"] != diagnostics["completed"]:
        raise ValueError("Adapter stopped with incomplete worker diagnostics")
    if diagnostics["udp_received"] != (diagnostics["invalid"] +
                                      diagnostics["enqueued"] + diagnostics["queue_full"]):
        raise ValueError("Inconsistent adapter input counters")
    if diagnostics["enqueued"] != diagnostics["started"] + diagnostics["abandoned_at_cutoff"]:
        raise ValueError("Inconsistent adapter queue counters")
    if diagnostics["success"] + diagnostics["failed"] != diagnostics["completed"]:
        raise ValueError("Inconsistent adapter completion counters")
    ratio = len(within) / len(sent)
    return {"sent_unique": len(sent), "received_unique": len(received),
            "delivery_ratio": len(received) / len(sent),
            "received_by_cutoff": len(within), "delivery_by_cutoff": ratio,
            "baseline_warning": bool(loss == 0 and min_baseline_delivery is not None
                                     and ratio < min_baseline_delivery),
            "adapter_udp_received": diagnostics["udp_received"],
            "adapter_queue_full": diagnostics["queue_full"],
            "adapter_abandoned": diagnostics["abandoned_at_cutoff"],
            "duplicate_receive_rows": len(r) - len(received),
            "pcap_bytes": size}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenario", choices=("K1", "K2"), required=True)
    ap.add_argument("--mode", choices=("both", "keep-alive", "new"), default="both")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--sensors", type=int, default=20)
    ap.add_argument("--output", type=Path, default=ROOT / "results" / "http")
    ap.add_argument("--min-baseline-delivery", type=float, default=None,
                    help="Optional smoke-only zero-loss diagnostic threshold (0..1)")
    args = ap.parse_args()
    if args.min_baseline_delivery is not None and not 0 <= args.min_baseline_delivery <= 1:
        ap.error("--min-baseline-delivery must be in [0, 1]")
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        ap.error("Run as root on Ubuntu with Mininet (sudo)")
    if args.repeats < 1 or not 10 <= args.sensors <= 100:
        ap.error("Require repeats >= 1 and sensors 10..100")

    root = args.output.resolve() / args.scenario
    root.mkdir(parents=True, exist_ok=True)
    index = root / "index.csv"
    fields = ["scenario", "mode", "loss_percent_each_direction", "repeat",
              "status", "sent_unique", "received_unique", "delivery_ratio",
              "duplicate_receive_rows", "pcap_bytes", "directory", "error",
              "received_by_cutoff", "delivery_by_cutoff", "baseline_warning",
              "adapter_udp_received", "adapter_queue_full", "adapter_abandoned"]
    with index.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        if index.stat().st_size == 0:
            writer.writeheader()
        for loss, mode in configurations(args.scenario, args.mode):
            for repeat in range(1, args.repeats + 1):
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                directory = root / f"{mode}_loss{loss}_r{repeat:02d}_{stamp}"
                directory.mkdir()
                command = [sys.executable, str(RUN_ONE),
                           "--topo-file", str(ROOT / "topology" / "topo.py"),
                           "--sensor-script", str(ROOT / "sensor.py"),
                           "--scenario", args.scenario,
                           "--mode", mode, "--n-sensors", str(args.sensors),
                           "--jitter", "--output-dir", str(directory)]
                if args.scenario == "K2":
                    command += ["--loss", str(loss), "--rtt", "100", "--rate", "10mbit"]
                meta = {"scenario": args.scenario, "mode": mode,
                        "loss_percent_each_direction": loss, "repeat": repeat,
                        "directory": str(directory), "status": "FAILED", "error": ""}
                (directory / "command.json").write_text(json.dumps(command, indent=2))
                try:
                    with (directory / "run.log").open("w", encoding="utf-8") as log:
                        subprocess.run(command, cwd=ROOT, stdout=log,
                                       stderr=subprocess.STDOUT, check=True)
                    meta.update(verify(directory, args.sensors, loss, mode, args.scenario,
                                       args.min_baseline_delivery))
                    with (directory / "analysis.log").open("w", encoding="utf-8") as log:
                        subprocess.run([sys.executable, str(ANALYZE),
                                        "--run-dir", str(directory), "--no-plots"],
                                       cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
                    if meta["baseline_warning"]:
                        raise ValueError("Zero-loss delivery below smoke threshold; inspect raw evidence")
                    meta["status"] = "OK"
                except Exception as error:
                    meta["error"] = str(error)
                    (directory / "FAILED.txt").write_text(str(error) + "\n")
                (directory / "run_meta.json").write_text(json.dumps(meta, indent=2))
                writer.writerow(meta)
                file.flush()
                print(f"{meta['status']}: {directory}", flush=True)
                if meta["status"] != "OK":
                    print("Stopping on first failure; inspect run.log/analysis.log", file=sys.stderr)
                    return 1
    print("Completed real experiment index:", index)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
