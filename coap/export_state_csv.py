#!/usr/bin/env python3
"""Export real CoAP gateway state events to state.csv (never synthetic data).

Usage: python3 coap/export_state_csv.py results/coap/K7/<run-dir>
Input is adapter_coap.csv.events.csv created by coap_adapter.py.
"""
import argparse
import csv
from pathlib import Path

def export(run_dir: Path) -> int:
    source = run_dir / "adapter_coap.csv.events.csv"
    dest = run_dir / "state.csv"
    if not source.is_file():
        raise FileNotFoundError(f"Missing real gateway events: {source}")
    with source.open(newline="", encoding="utf-8") as input_file:
        reader = csv.DictReader(input_file)
        needed = {"t", "sample_lost", "p_hat", "state", "mode_next", "k_next"}
        if not reader.fieldnames or not needed.issubset(reader.fieldnames):
            raise ValueError(f"Invalid gateway event columns: {reader.fieldnames}")
        rows = list(reader)
    with dest.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=sorted(needed))
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    args = ap.parse_args()
    n = export(args.run_dir)
    print(f"Wrote {n} genuine gateway events to {args.run_dir / 'state.csv'}")
