#!/usr/bin/env python3
"""Analyze *actual* MQTT K1 experiment folders produced by run_mqtt_k1.py.

No fabricated/synthetic measurements. All metrics derived from sensor_h*.csv
and server.csv; do not interpret delivery as pure MQTT loss because the
upstream sensor->gateway leg is UDP.
"""
from __future__ import annotations
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

def read_rows(path: Path, expected: set[str]) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not expected.issubset(reader.fieldnames):
            raise ValueError(f"{path}: expected columns {sorted(expected)}")
        return list(reader)

def pct(items: list[float], q: float):
    if not items:
        return None
    ordered = sorted(items)
    return ordered[max(0, math.ceil(len(ordered) * q) - 1)]

def analyze_run(directory: Path) -> dict:
    info_file = directory / "summary.json"
    if not info_file.exists():
        raise FileNotFoundError(f"No completed run summary: {directory}")
    metadata = json.loads(info_file.read_text(encoding="utf-8"))
    if (directory / "FAILED.txt").exists():
        raise ValueError(f"Run marked FAILED: {directory}")
    files = sorted(directory.glob("sensor_h*.csv"))
    if not files:
        raise FileNotFoundError(f"No sensor logs in {directory}")
    sent = {}
    bad_time = 0
    for f in files:
        for row in read_rows(f, {"sensor_id", "seq", "send_epoch_ns"}):
            key = (int(row["sensor_id"]), int(row["seq"]))
            if key in sent:
                raise ValueError(f"Duplicate sensor send key {key}")
            ts = int(row["send_epoch_ns"])
            if ts <= 0:
                bad_time += 1
            sent[key] = ts
    rec = defaultdict(list)
    for row in read_rows(directory / "server.csv", {"sensor_id", "seq", "recv_epoch_ns"}):
        key = (int(row["sensor_id"]), int(row["seq"]))
        rec[key].append(int(row["recv_epoch_ns"]))
    if not sent:
        raise ValueError("Empty sensor send logs")
    missing = sorted(sent.keys() - rec.keys())
    unexpected = sorted(rec.keys() - sent.keys())
    matched = sent.keys() & rec.keys()
    delays = [(min(rec[k]) - sent[k]) / 1e6 for k in matched]
    negative_delays = sum(x < 0 for x in delays)
    if negative_delays:
        raise ValueError("Receive timestamp predates sensor send timestamp: clock/log anomaly")
    duplicates = sum(max(0, len(values) - 1) for values in rec.values())
    pcap = directory / "mqtt.pcap"
    result = {
        "run_dir": str(directory),
        "scenario": metadata.get("scenario"), "qos": metadata.get("qos"),
        "repeat": metadata.get("repeat"), "sensor_count": metadata.get("sensor_count"),
        "sent_unique": len(sent),
        "received_rows": sum(len(v) for v in rec.values()),
        "received_unique": len(rec),
        "matched_unique": len(matched),
        "missing_count": len(missing),
        "unexpected_count": len(unexpected),
        "duplicate_rows": duplicates,
        "delivery_ratio": len(matched) / len(sent),
        "avg_delay_ms": statistics.mean(delays) if delays else None,
        "median_delay_ms": statistics.median(delays) if delays else None,
        "p95_delay_ms": pct(delays, .95),
        "max_delay_ms": max(delays) if delays else None,
        "bad_sensor_timestamps": bad_time,
        "pcap_exists": pcap.is_file(),
        "pcap_bytes": pcap.stat().st_size if pcap.exists() else 0,
        "interpretation": "End-to-end UDP sensor to MQTT subscriber, not MQTT-only packet loss",
    }
    return result

def write_csv(path: Path, items: list[dict]):
    fields = ["run_dir", "scenario", "qos", "repeat", "sensor_count",
              "sent_unique", "received_rows", "received_unique", "matched_unique",
              "missing_count", "unexpected_count", "duplicate_rows",
              "delivery_ratio", "avg_delay_ms", "median_delay_ms",
              "p95_delay_ms", "max_delay_ms", "pcap_exists", "pcap_bytes",
              "bad_sensor_timestamps", "interpretation"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("results_dir", type=Path, help="Folder with qos*_r* run directories")
    p.add_argument("--output", type=Path, help="CSV summary; default results_dir/mqtt_summary.csv")
    args = p.parse_args()
    base = args.results_dir.resolve()
    paths = sorted(p for p in base.glob("qos*_r*") if p.is_dir())
    if not paths:
        p.error("No experiment folders; first run Mininet experiment")
    rows = []
    for path in paths:
        try:
            row = analyze_run(path)
            rows.append(row)
            print(f"{path.name}: sent={row['sent_unique']} received={row['matched_unique']} "
                  f"delivery={row['delivery_ratio']:.2%}, p95={row['p95_delay_ms']}")
        except (ValueError, FileNotFoundError, KeyError) as exc:
            print(f"SKIP {path.name}: {exc}")
    if not rows:
        p.error("No valid experimental run to analyze")
    output = args.output or base / "mqtt_summary.csv"
    write_csv(output, rows)
    print(f"Saved {len(rows)} verified run rows to {output}")
    for qos in sorted({r["qos"] for r in rows}):
        items = [r for r in rows if r["qos"] == qos]
        ratios = [r["delivery_ratio"] for r in items]
        latencies = [r["p95_delay_ms"] for r in items if r["p95_delay_ms"] is not None]
        print(f"QoS{qos}: n={len(items)}, mean_delivery={statistics.mean(ratios):.2%}, "
              f"mean_run_p95_ms={statistics.mean(latencies) if latencies else 'N/A'}")
    print("Note: this summarizes existing real files; no Mininet run is performed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
