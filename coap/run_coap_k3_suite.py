#!/usr/bin/env python3
"""Run CoAP Mininet experiment batches, preserving genuine CSV/PCAP evidence.

Example (from repo root, root privileges required):
  sudo python3 coap/run_coap_k3_suite.py --scenario K3 --repeats 1

Only actual runs are accepted; no simulated measurements are generated here.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
RUNNER = Path(__file__).with_name("run_coap_mininet.py")

def plan(scenario):
    if scenario == "K1":
        return [(p, 0.0, 10.0, ["60:0"]) for p in ("non", "con")]
    if scenario == "K2":
        return [(p, loss, 50.0, [f"60:{loss:g}"])
                for loss in (0.0, 5.0, 10.0, 20.0) for p in ("non", "con")]
    if scenario == "K3":
        return [(p, 0.0, rtt/2, ["60:0"]) for rtt in (20, 100, 300) for p in ("non", "con")]
    if scenario == "K7":
        return [(p, None, 50.0, ["60:1", "60:15", "60:1"])
                for p in ("non", "con", "adaptive", "adaptive_batch")]
    raise ValueError("Invalid scenario")

def audit_run(folder, expected_sensors):
    required = ["server_coap.csv", "adapter_coap.csv", "adapter_coap.csv.summary.json",
                "phases.csv", "qdisc_hg.txt", "qdisc_r1.txt",
                "gw_wan.pcap", "run.log"]
    absent = [name for name in required if not (folder / name).is_file()]
    if absent:
        raise RuntimeError("Missing evidence: " + ", ".join(absent))
    if (folder / "gw_wan.pcap").stat().st_size <= 24:
        raise RuntimeError("PCAP appears empty")
    with (folder / "server_coap.csv").open(newline="") as f:
        received = list(csv.DictReader(f))
    with (folder / "adapter_coap.csv").open(newline="") as f:
        forwarded = list(csv.DictReader(f))
    sensor_files = list((folder / "sensors").glob("sensor_h*.csv"))
    if len(sensor_files) != expected_sensors:
        raise RuntimeError(f"Expected {expected_sensors} sensor CSV files, found {len(sensor_files)}")
    sent = set()
    for f in sensor_files:
        with f.open(newline="") as handle:
            for row in csv.DictReader(handle):
                sent.add((int(row["sensor_id"]), int(row["seq"])))
    rec_keys = {(int(x["sid"]), int(x["seq"])) for x in received}
    fw_keys = {(int(x["sid"]), int(x["seq"])) for x in forwarded}
    if not sent or not forwarded or not received:
        raise RuntimeError("Empty genuine sensor, adapter, or server records")
    return {"sent_unique": len(sent), "adapter_unique": len(fw_keys & sent),
            "received_unique": len(rec_keys & sent),
            "delivery_ratio": len(rec_keys & sent) / len(sent),
            "server_rows": len(received),
            "pcap_bytes": (folder / "gw_wan.pcap").stat().st_size}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("K3",), required=True)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--sensors", type=int, default=20)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "coap")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Requires sudo on Ubuntu with Mininet")
    if args.repeats < 1 or not 10 <= args.sensors <= 100:
        parser.error("repeats >=1 and sensors 10..100 required")
    base = args.out.resolve() / args.scenario
    base.mkdir(parents=True, exist_ok=True)
    index_path = base / "index.csv"
    fields = ["scenario","policy","loss_percent_each_direction","delay_each_direction_ms",
              "repeat","status","sent_unique","adapter_unique","received_unique",
              "delivery_ratio","server_rows","pcap_bytes","state_events","directory","error"]
    with index_path.open("a", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        if index_path.stat().st_size == 0:
            writer.writeheader()
        for policy, loss, delay, phases in plan(args.scenario):
            for repeat in range(1, args.repeats + 1):
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                name = f"{policy}_rtt{delay*2:g}_r{repeat:02d}_{stamp}"
                folder = base / name
                folder.mkdir()
                cmd = [sys.executable, str(RUNNER), "--sensors", str(args.sensors),
                       "--policy", policy, "--phases", *phases,
                       "--delay-ms", str(delay), "--rate-mbit", "10",
                       "--loss-dir", "both", "--jitter", "--pcap",
                       "--out", str(folder)]
                info = {"scenario": args.scenario, "policy": policy,
                        "loss_percent_each_direction": loss,
                        "delay_each_direction_ms": delay, "repeat": repeat,
                        "status": "FAILED", "directory": str(folder), "error": ""}
                (folder / "command.json").write_text(json.dumps(cmd, ensure_ascii=False, indent=2))
                try:
                    with (folder / "run.log").open("w", encoding="utf-8") as log:
                        subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
                    info.update(audit_run(folder, args.sensors))
                    if info["sent_unique"] != args.sensors * 60:
                        raise RuntimeError("Incomplete sensor send logs")
                    if args.scenario == "K7" and policy.startswith("adaptive"):
                        from export_state_csv import export
                        state_events = export(folder)
                        if state_events == 0:
                            raise RuntimeError("No real adaptive gateway state events recorded")
                        info["state_events"] = state_events
                    info["status"] = "OK"
                except Exception as exc:
                    info["error"] = str(exc)
                    (folder / "FAILED.txt").write_text(str(exc) + "\n")
                    print(f"FAILED {folder}: {exc}", file=sys.stderr)
                (folder / "run_meta.json").write_text(json.dumps(info, indent=2))
                writer.writerow(info)
                out.flush()
                print(f"{info['status']}: {folder}")
                if info["status"] != "OK":
                    print("Stopping sweep after first failure; inspect run.log and evidence", file=sys.stderr)
                    return 1
    print(f"Completed genuine runs; index: {index_path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
