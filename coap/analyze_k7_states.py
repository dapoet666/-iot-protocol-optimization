#!/usr/bin/env python3
"""Reproduce K7 phase-by-phase state analysis from the REAL uploaded CoAP ZIP.

Usage:
  python3 coap/analyze_k7_states.py ket_qua_thuc_nghiem_coap_lan.zip --output k7_state_phase_audit.csv
No Mininet simulation or fabricated network measurements are performed.
"""
import argparse
import csv
import io
import json
import zipfile
from pathlib import Path


def read_csv(archive, member):
    with archive.open(member) as source:
        return list(csv.DictReader(io.TextIOWrapper(source, encoding="utf-8")))


def summarize_run(events, phases, run_name, policy):
    if not events or not phases:
        raise ValueError(f"Missing K7 gateway state/phase logs: {run_name}")
    transitions = []
    prev = "good"
    for ev in sorted(events, key=lambda row: float(row["t"])):
        state = ev["state"]
        if state not in ("good", "bad"):
            raise ValueError(f"Invalid gateway state: {state}")
        if state != prev:
            transitions.append((float(ev["t"]), state))
        prev = state
    rows = []
    for phase in phases:
        start, end = float(phase["t_start"]), float(phase["t_end"])
        if end <= start:
            raise ValueError(f"Invalid phase: {run_name}")
        state = "good"
        for t, new_state in transitions:
            if t < start:
                state = new_state
            else:
                break
        cursor, bad_seconds, switches = start, 0.0, 0
        for t, new_state in transitions:
            if start <= t < end:
                if state == "bad":
                    bad_seconds += t - cursor
                switches += 1
                cursor = t
                state = new_state
        if state == "bad":
            bad_seconds += end - cursor
        rows.append({
            "run": run_name,
            "policy": policy,
            "phase": int(phase["phase"]),
            "nominal_loss_percent_each_direction": float(phase["loss_pct"]),
            "phase_duration_s": round(end - start, 3),
            "state_switches": switches,
            "bad_state_seconds": round(bad_seconds, 3),
            "bad_state_fraction": round(bad_seconds / (end - start), 6),
            "state_samples": sum(start <= float(ev["t"]) < end for ev in events),
            "switches_after_run": sum(t >= float(phases[-1]["t_end"]) for t, _ in transitions),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=Path("k7_state_phase_audit.csv"))
    args = parser.parse_args()
    prefix = "results/coap/K7/"
    rows = []
    with zipfile.ZipFile(args.archive) as archive:
        names = set(archive.namelist())
        bases = sorted({
            name[:-len("state.csv")] for name in names
            if name.startswith(prefix) and name.endswith("/state.csv")
            and name.count("/") == 4
        })
        for base in bases:
            run = base.rstrip("/").split("/")[-1]
            policy = run.split("_lossdynamic_")[0]
            if policy not in ("adaptive", "adaptive_batch"):
                continue
            needed = [base + name for name in ("state.csv", "phases.csv", "run_meta.json")]
            if any(name not in names for name in needed):
                raise ValueError(f"Incomplete K7 evidence: {run}")
            with archive.open(base + "run_meta.json") as file:
                meta = json.load(file)
            if meta.get("status") != "OK":
                raise ValueError(f"Non-OK official K7 run: {run}")
            rows.extend(summarize_run(read_csv(archive, base + "state.csv"),
                                      read_csv(archive, base + "phases.csv"),
                                      run, policy))
    if len(rows) != 18:
        raise ValueError(f"Expected 6 adaptive runs x 3 phases = 18 rows; found {len(rows)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Verified 6 adaptive K7 runs and wrote {len(rows)} phase rows: {args.output}")
    for policy in ("adaptive", "adaptive_batch"):
        for phase in (1, 2, 3):
            group = [row for row in rows if row["policy"] == policy and row["phase"] == phase]
            n = len(group)
            print(f"{policy:14} phase {phase}: "
                  f"switches={sum(row['state_switches'] for row in group)}; "
                  f"avg_bad_s={sum(row['bad_state_seconds'] for row in group) / n:.2f}")


if __name__ == "__main__":
    main()
