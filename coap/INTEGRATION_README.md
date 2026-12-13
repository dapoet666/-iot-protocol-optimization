# CoAP integration workbench — Group 11 (2026-12-10)

This is an **isolated integration branch** based on `main`; the original `CoAP` branch and `main` are unchanged until the PR is reviewed/merged.

## Files and provenance
- `coap/coap_lite.py`, `coap/coap_server.py`, `coap/coap_adapter.py`, `coap/quick_stats.py`, `coap/k7_phases.py`, `coap/run_coap_mininet.py`, `coap/fake_sensors.py`, `coap/lossy_proxy.py`: copied from Hiệp/Tuấn Anh's existing `CoAP` branch (original commit: `9d0df39bee812dbc0a5ab11302cedf599b73fa37`) and selectively integrated.
- `coap/tuan_anh/raw/`: all **10 uploaded original files**, including both distinctly named versions `coap_sim.py` and `coap_sim (1).py`. Kept verbatim; no data overwritten. Files `fig1_timeseries.csv`, `fig2_tradeoff.csv`, `fig3_beta.csv` contain *simulated*, not Mininet, measurements.
- `coap/run_coap_suite.py`: new K1/K2/K7 batch runner which validates evidence and stops on failed runs.
- `coap/tests/smoke_local.py`: standalone local UDP gateway/server smoke test.
- `coap/export_state_csv.py`: exports real K7 gateway EWMA state observations to `state.csv`; suite invokes it for adaptive policies and fails if no events.
- `.github/workflows/coap-smoke.yml`: GitHub Actions smoke check added; confirm that the repository actually executes the workflow before treating CI as passed.

## Static integration corrections
1. `coap/run_coap_mininet.py`: finds the shared `topology/topo.py` and `sensor.py` from repository root; routes now use `ip route replace`.
2. `coap/quick_stats.py`: accepts `--sensors-dir` and compares actual sensor send logs against gateway/server, instead of only gateway/server.
3. The prior branch's `quick_stats.py` did not accept a `--sensors-dir` flag, although `run_coap_mininet.py` passed it.

## Checks already performed outside Mininet
- Five uploaded Tuấn Anh Python scripts compiled with `python -m py_compile`.
- `coap_sim.py --seeds 2` successfully completed a short Monte Carlo run.
- Regenerating the 3 figure datasets with the **unmodified uploaded** `coap_sim.py` and `k7_figures_data.py` matched all common CSV columns exactly. The uploaded `fig3_beta.csv` also includes `switches_p5`, `switches_p5_ci`, **not produced by the supplied figure script**; provenance for these two columns must be provided or they must be excluded.
- `coap_sim (1).py --b-non 55 --seeds 1` produced `always_non` 55 bytes/message: the `--b-non` override **does work**. The earlier suspicion that it was a local-variable bug was incorrect.
- None of these checks verifies Mininet execution.

## Run commands (on an Ubuntu host with Mininet installed; from repository root)

Checkout this integration branch and test the *real local* UDP gateway/server pipeline without Mininet:
```bash
git fetch origin
git switch integration/coap-k7-20261210
python3 coap/tests/smoke_local.py
```

Then test one K1/K2 run at a time before launching 10 repeats:
```bash
sudo python3 coap/run_coap_suite.py --scenario K1 --repeats 1
sudo python3 coap/run_coap_suite.py --scenario K2 --repeats 1
sudo python3 coap/run_coap_suite.py --scenario K7 --repeats 1
```
**Do not run the three suites in parallel on the same machine**: each runner creates a Mininet instance and binds the same addresses and ports. The 10-repeat run is only appropriate after the single-repeat suite passes.

For a full repeat batch:
```bash
sudo python3 coap/run_coap_suite.py --scenario K1 --repeats 10
sudo python3 coap/run_coap_suite.py --scenario K2 --repeats 10
```

K1: 20 sensors, QoS-like CoAP policies NON/CON, 10ms delay each WAN direction, loss 0%, 10Mbit each direction.
K2: 20 sensors, NON/CON, 50ms delay each direction, WAN loss 0/5/10/20% per direction, 10Mbit each direction.
K7: 20 sensors, 3 phases (60s loss1% → 60s loss15% → 60s loss1% each direction), fixed NON, fixed CON, adaptive, adaptive_batch. **These are Hiệp gateway policies and do not exactly correspond to all four policy labels of Tuấn Anh's Monte Carlo (which has threshold instead of adaptive_batch).** Align claims in the report before plotting them together.

Results saved under `results/coap/K1|K2|K7`; `index.csv` includes delivery counts and `FAILED` results, and each run directory has CSV, PCAP and logs. Never replace failed Mininet experiments with Monte Carlo results.

## Work that requires classmates' real Linux/Mininet machines
1. **Hiệp + Gia Bảo**: run the local smoke test and one Mininet K1 run; send exact traceback and `run.log` on failure. Verify IP routing, qdisc and MQTT-vs-CoAP sensor parameters.
2. **Hiệp**: after smoke and K1, run K2 and K7 suites on the same topology settings, keep PCAP/CSV/log/metadata from each run.
3. **Tuấn Anh**: verify semantics of CoAP CON/NON/ACK and the measured packet sizes for the actual custom gateway; avoid assuming aiocoap and custom wire format are identical.
4. **Tuấn Anh**: provide provenance or original script for the two `fig3_beta.csv` extra columns; confirm K7 policy mismatch and choose a documented comparison mapping.
5. **Tuấn Anh**: the DTLS capture was on local loopback with OpenSSL; if K6 requires WAN/Mininet TLS/DTLS results, run that experiment or disclose clearly it was only loopback. The ~1s delay before ApplicationData is scripted sleep, **not handshake time**.
6. **Group**: review PR, only then merge into `main`. No Google Sheets status for others changed.

## Important protocol and measurement cautions
- The common 10-byte sensor message is `!HIf` and is compatible with Hiệp's decoder. On `main`, the sensor UDP destination port is 5000; the integrated runner explicitly configures adapter listening on port 5000.
- CoAP acknowledgments are relevant to **CON**; Hiệp's NON implementation deliberately does not return application response.
- From each CoAP run, compare unique `(sensor_id, seq)` records from **sensor** to server, not just adapter to server (LAN loss may otherwise be hidden).
- Re-check time window and late ACK behavior before a final causal conclusion. MQTT has a separate timing issue already audited.
- Some old README instructions refer to port 9000 or independent `topo.py`; the shared integration runner is the authoritative path for this branch.
