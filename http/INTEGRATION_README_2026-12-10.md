# HTTP integration workbench (10/12/2026)

This branch is based on `main`; it does **not** modify Thành Lâm's HTTP code on `main` until peer review.

## Fairness bug fixed

Previously `http/run_one.py` cleared all WAN qdiscs for K1. MQTT K1 and CoAP K1 were measured with **target RTT 20 ms, WAN bandwidth 10 Mbps, loss 0%**, whereas HTTP K1 previously had effectively an unconstrained/near-zero-delay WAN. This made the protocol comparison inconsistent.

The HTTP K1 branch now applies **10 ms delay on each WAN direction + 10 Mbps per direction + 0% loss** and writes this configuration to `metadata.json` alongside actual `qdisc_hg_start.txt` and `qdisc_r1_start.txt` snapshots.

K2 uses **50 ms delay per WAN direction, 10 Mbps per direction**, and loss `0,5,10,20%` on both directions. Connection choices are `keep-alive` and `new`; **report these as HTTP subvariants**, rather than conflating them with CoAP CON/NON or MQTT QoS 0/1.

## What can be run without Mininet?

Code review, data schema validation and report methodology; no real HTTP K1/K2 experiment is present in `main` at the time of integration. Never invent HTTP outcomes or use synthetic data as evidence.

## How to run on a real Ubuntu Mininet host

```bash
git fetch origin
git switch integration/http-k1-k2-20261210
# Start with one repeat per configuration; stop and send log if any fails.
sudo python3 http/run_http_suite.py --scenario K1 --repeats 1
sudo python3 http/run_http_suite.py --scenario K2 --repeats 1
# Official runs ONLY after the smoke suites pass:
sudo python3 http/run_http_suite.py --scenario K1 --repeats 10
sudo python3 http/run_http_suite.py --scenario K2 --repeats 10
```

The suite calls the existing `http/run_one.py` with the actual `topology/topo.py` and `sensor.py` paths, requests PCAP capture, verifies sender/receiver logs, then runs `http/analyze.py --no-plots`. It stops on the first missing/failed run and saves `run.log`, `analysis.log`, `command.json`, metadata and `FAILED.txt` where appropriate.

**Do not run MQTT, CoAP and HTTP Mininet experiments simultaneously on one host.** Avoid duplicate official rows: the sweep CSV appends to `index.csv` across separate invocations, and dry runs must be segregated from the official 10-repeat batch for final analysis.

## Handoff needed from Thành Lâm / an available Mininet operator

1. Run the single-repeat suite and send complete `run.log` on error.
2. After validation, collect the official HTTP runs (K1 20 runs, K2 80 runs if both connection modes are required) with CSV, PCAP, metadata, qdisc snapshots and indices.
3. Upload the result ZIP; then Duy Anh + assistant can **independently audit CSV/PCAP and prepare cross-protocol comparison**.

## Measurement cautions

- MQTT, CoAP, HTTP all have a `sensor.py` UDP leg to their gateway, followed by a protocol-specific WAN leg.
- The application's HTTP/1.1 response semantics and connection handling should not be confused with QoS or CoAP ACK semantics.
- The `tc` settings are configured targets; check snapshots and report the experimental topology honestly.
- Security/TLS results must be presented separately from unsecured baseline tests.
