# A9 — Independent audit of Lân CoAP Mininet evidence (2026-12-10)

**Source:** ZIP `ket_qua_thuc_nghiem_coap_lan.zip`, uploaded by Vũ Hoàng Lân to branch `CoAP` (2026-12-10, commit `6b28989f93cf`). Original GitHub ZIP: https://github.com/dapoet666/-iot-protocol-optimization/blob/CoAP/ket_qua_thuc_nghiem_coap_lan.zip

**Audit performed against the actual contents of the user-uploaded ZIP, not against a generated fixture.** It does not represent a fresh Mininet run.

## Selection of official runs

For K1 and K2, take the `results/coap/K1/index.csv` and `results/coap/K2/index.csv` rows, **not** `logs_coap/dry_run_backup` or `logs_coap/k2_part1_58runs`.

For K7, `results/coap/K7/index.csv` contains 18 OK rows, of which 6 are superseded initial runs for fixed NON/CON; choose the **latest row per (policy, repeat)** to obtain the latest clean 12-run suite. The `logs_coap/07_official_k7_clean.log` explicitly records the 12 clean runs.

| Scenario | Official successful runs | Configuration |
|---|---:|---|
| K1 | 20 | 20 sensors, NON/CON, 10 repeats each, 10 ms netem delay per WAN direction, 0% WAN loss, 10 Mbps |
| K2 | 80 | 20 sensors, NON/CON, 4 WAN loss settings (0%, 5%, 10%, 20%), 10 repeats per setting, 50 ms netem delay per WAN direction, 10 Mbps |
| K7 | 12 | 20 sensors, four policies (NON, CON, adaptive, adaptive_batch), 3 repeats each; three phases of 60 s with WAN loss 1%→15%→1% each direction |
| **Total** | **112** | 1,200 sensor send records/run (K1/K2); 3,600 sensor send records/run (K7) |

## Evidence verification

For **every one of the 112 selected runs**:
- `run_meta.json` status is `OK`; `server_coap.csv`, `adapter_coap.csv`, `adapter_coap.csv.summary.json`, `phases.csv`, `command.json`, network qdisc snapshots and `run.log` are present.
- Exactly **20 sensor CSVs** exist; every record uses a unique `(sensor_id, seq)` key; per-run send counts match 1,200 / 3,600.
- Counts of unique sensor messages at adapter and server, rows of server CSV, and PCAP byte sizes all match `run_meta.json`; no duplicate or unexpected sensor keys were found.
- Each PCAP has a valid classic PCAP header and parseable, complete packet records. Spot-checked Ethernet/IPv4/UDP traffic is on CoAP port 5683; fixed NON samples contain NON requests, fixed CON samples contain CON requests and ACKs.
- `state.csv` for each of the six adaptive/adaptive_batch official K7 runs is populated.

**Caveat:** The presence of PCAP + qdisc snapshot plus logs supports a genuine network measurement, but does not independently prove Mininet configuration, device calibration, or a specific author's execution history. Qdisc snapshots show the end of the run, not every phase; `phases.csv` records intended transitions.

## K1 (real CSV)

| Policy | Sent | Received | End-to-end delivery | Mean of run-level average end-to-end delays | Mean of run-level p95 delays |
|---|---:|---:|---:|---:|---:|
| NON | 12,000 | 12,000 | 100% | 11.385 ms | 12.168 ms |
| CON | 12,000 | 12,000 | 100% | 11.209 ms | 11.795 ms |

## K2 (real CSV)

| WAN loss per direction | Policy | Sent | Received | Delivery | Mean of run-level avg end-to-end delays | Mean of run-level p95 delays |
|---|---|---:|---:|---:|---:|---:|
| 0% | NON | 12,000 | 12,000 | 100% | 51.219 ms | 51.748 ms |
| 0% | CON | 12,000 | 12,000 | 100% | 51.290 ms | 51.922 ms |
| 5% | NON | 12,000 | 11,383 | 94.858% | 51.361 ms | 52.094 ms |
| 5% | CON | 12,000 | 12,000 | 100% | 184.168 ms | 462.517 ms |
| 10% | NON | 12,000 | 10,724 | 89.367% | 51.128 ms | 51.575 ms |
| 10% | CON | 12,000 | 11,999 | 99.992% | 358.183 ms | 2,630.442 ms |
| 20% | NON | 12,000 | 9,521 | 79.342% | 51.340 ms | 51.792 ms |
| 20% | CON | 12,000 | 11,981 | 99.842% | 799.337 ms | 2,987.954 ms |

## K7, clean 12-run suite (real CSV)

| Policy | Sent | Received | Delivery ratio | Delivered within 2 seconds / sent | Mean of run-level average delays |
|---|---:|---:|---:|---:|---:|
| NON | 10,800 | 10,202 | 94.463% | 94.463% | 51.064 ms |
| CON | 10,800 | 10,800 | 100% | 94.111% | 242.141 ms |
| adaptive | 10,800 | 10,604 | 98.185% | 94.278% | 191.455 ms |
| adaptive_batch | 10,800 | 10,735 | 99.398% | 94.463% | 265.081 ms |

Values within 2 seconds are calculated from `sensor_h*.csv` send timestamps and `server_coap.csv` receive timestamps, considering lost messages as not delivered in time. These are end-to-end metrics, not CoAP-only packet loss.

**Key implication:** CON improves eventual delivery at the expense of delivery delay. On the chosen 2-second deadline, policy ranking differs from eventual delivery. Do not claim that an adaptive policy beats all baselines on all metrics.

## K7 algorithmic limitations and remaining verification

- The actual Hiệp gateway implements `non`, `con`, `adaptive`, `adaptive_batch`. Tuấn Anh's Monte Carlo sim implements `always_non`, `always_con`, `threshold`, `adaptive`. **These are not the same four policies.** Do not merge the resulting charts as if they directly correspond.
- Gateway `coap_adapter.py` estimates missing ACK outcomes using an EWMA and uses `hi=0.10`, `lo=0.03`, dwell 10s. In the 3 clean adaptive K7 runs, `state.csv` records **12, 12, 13 state changes**; adaptive_batch records **9, 10, 9**. State changes also occur during nominal 1%-loss phases. This is a documented instability/false switch concern; it is **not proof** that a proposed fix improves metrics. Coordinate threshold/tuning with Hiệp and validate before any conclusion or rerun.
- Some earlier attempts failed during K2, and logs show Lân performed resume/retries. The final K2 official `index.csv` contains 80 OK runs and is internally consistent. Do not count old failed attempts as official results.
- These experiments establish CoAP operation in Mininet on the integrated topology. Tuấn Anh's `measure_dtls.py` and `measure_coap.py` are **loopback** experiments, not DTLS integrated into the CoAP gateway on the WAN. K6 DTLS overhead must be accurately described.
- Confirm that IEEE / course rubric actually requires K5, separate DTLS-on-WAN, or additional simulation comparisons before declaring the *entire Group 11 project* complete.

## Recommended actions

1. **No full rerun of K1/K2/K7 is needed** solely to obtain data: the 112 official CoAP runs are present, complete and internally consistent.
2. **Hiệp:** review live gateway K7 policy, justify repeated state switching and settle policy definition/report language. Only rerun a *targeted K7 variant* if the algorithm changes.
3. **Tuấn Anh:** map or distinguish simulation vs real K7 policies, clarify DTLS is loopback only, provide provenance for extra `fig3_beta.csv` columns.
4. **Duy Anh + assistant:** combine the verified CoAP results with the MQTT audit and HTTP once that evidence is available; create side-by-side charts, methods and limitations without inventing results.

This document is a point-in-time audit of Lân's ZIP, not a verification of his physical machine setup.
