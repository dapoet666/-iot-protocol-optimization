#!/usr/bin/env python3
"""Audit actual HTTP ZIP evidence without Mininet or synthetic data.

From repository root:
  python3 http/audit_http_zip.py "http/results HTTP.zip" --output http_archive_audit.csv
Also works with subsequent ZIP uploads using the same results/K1, results/K2 layout.
"""
import argparse
from collections import defaultdict
import csv
import io
import json
import math
from pathlib import Path
import statistics
import zipfile


def rows(archive, path):
    with archive.open(path) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def audit(archive):
    names = set(archive.namelist())
    prefixes = sorted({name[:-len("metadata.json")] for name in names
                       if name.startswith(("results/K1/", "results/K2/"))
                       and name.endswith("/metadata.json")
                       and name.count("/") == 3})
    audit_rows = []
    for prefix in prefixes:
        scenario, run_name = prefix.strip("/").split("/")[1:]
        meta = json.loads(archive.read(prefix + "metadata.json"))
        sent = {}
        duplicate_sends = 0
        sensor_files = 0
        for sid in range(1, 21):
            path = prefix + f"sensor_h{sid}.csv"
            if path not in names:
                continue
            sensor_files += 1
            for item in rows(archive, path):
                key = int(item["sensor_id"]), int(item["seq"])
                if key in sent:
                    duplicate_sends += 1
                else:
                    sent[key] = int(item["send_epoch_ns"])
        received = {}
        recv_rows = 0
        duplicate_receives = 0
        for item in rows(archive, prefix + "receive.csv"):
            key = int(item["sensor_id"]), int(item["seq"])
            recv_rows += 1
            if key in received:
                duplicate_receives += 1
            else:
                received[key] = int(item["recv_epoch_ns"])
        matched = sent.keys() & received.keys()
        missing_from_sensor = len(received.keys() - sent.keys())
        delay_ms = [(received[key] - sent[key]) / 1e6 for key in matched]
        negative = sum(x < 0 for x in delay_ms)
        configured_wan = meta.get("wan", {})
        expected_rtt = 20 if scenario == "K1" else 100
        comparable = (
            configured_wan.get("rtt_ms") == expected_rtt
            and configured_wan.get("rate_limit") == "10mbit"
            and configured_wan.get("qdisc_applied") is True
            and meta.get("jitter") is True
        )
        expected = int(meta.get("n_sensors", 20) *
                       round(meta.get("duration_seconds", 60) /
                             meta.get("interval_seconds", 1)))
        complete = (sensor_files == 20 and len(sent) == expected
                    and duplicate_sends == 0 and duplicate_receives == 0
                    and missing_from_sensor == 0 and negative == 0)
        capture = archive.getinfo(prefix + "capture.pcap")
        sorted_delay = sorted(delay_ms)
        audit_rows.append({
            "scenario": scenario, "run": run_name, "mode": meta.get("http_mode"),
            "loss_pct": configured_wan.get("loss_percent_each_direction"),
            "rtt_target_ms": configured_wan.get("rtt_ms"),
            "rate_limit": configured_wan.get("rate_limit") or "",
            "qdisc_applied": configured_wan.get("qdisc_applied"),
            "jitter": meta.get("jitter"),
            "sensor_csv_files": sensor_files, "expected_sent_unique": expected,
            "sent_unique": len(sent), "received_unique": len(received),
            "matched_unique": len(matched), "received_rows": recv_rows,
            "duplicate_sensor_keys": duplicate_sends,
            "duplicate_receive_rows": duplicate_receives,
            "unexpected_server_keys": missing_from_sensor,
            "negative_delays": negative,
            "delivery_ratio": len(matched) / len(sent) if sent else "",
            "mean_delay_ms": statistics.mean(delay_ms) if delay_ms else "",
            "p95_delay_ms": sorted_delay[math.ceil(len(sorted_delay) * .95) - 1]
            if sorted_delay else "",
            "pcap_bytes": capture.file_size,
            "csv_integrity_ok": complete,
            "fair_k1_k2_comparison_config": comparable,
        })
    return audit_rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zipfile", type=Path)
    p.add_argument("--output", type=Path, default=Path("http_archive_audit.csv"))
    args = p.parse_args()
    with zipfile.ZipFile(args.zipfile) as archive:
        data = audit(archive)
    if not data:
        p.error("No results/K1 or results/K2 metadata directories in ZIP")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    failures = [x for x in data if not x["csv_integrity_ok"] or x["pcap_bytes"] <= 24]
    unfair = [x for x in data if not x["fair_k1_k2_comparison_config"]]
    groups = defaultdict(list)
    for x in data:
        groups[(x["scenario"], x["loss_pct"], x["mode"])].append(x)
    print(f"Found {len(data)} official runs, {len(failures)} incomplete,"
          f" {len(unfair)} not matching cross-protocol WAN setup.")
    for key, run_list in sorted(groups.items()):
        sent = sum(x["sent_unique"] for x in run_list)
        matched = sum(x["matched_unique"] for x in run_list)
        print(f"{key}: runs={len(run_list)} sent={sent} matched={matched}"
              f" delivery={matched/sent:.2%}" if sent else f"{key}: empty")
    for x in failures:
        print(f"INVALID {x['scenario']}/{x['run']}: "
              f"sent={x['sent_unique']}/{x['expected_sent_unique']},"
              f" duplicate_send={x['duplicate_sensor_keys']},"
              f" unexpected_receive={x['unexpected_server_keys']}")
    print("Audit CSV:", args.output)
    return 1 if failures or unfair else 0


if __name__ == "__main__":
    raise SystemExit(main())
