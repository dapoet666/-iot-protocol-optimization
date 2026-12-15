# K10 independent validation — 15/12/2026
Only run on the existing isolated Mininet lab. K1–K9 already complete; do not rerun them. This is extra evidence for the offline Decision Tree, not a live AI gateway.
Three representative modes: MQTT QoS0, CoAP CON, HTTP keep-alive (8 workers). All sensor records 10B, 1/s, jitter, 60s sensor sending, 10s additional common observation. Capture the same WAN point r1-eth0. RTT and rates are configured targets, not independent measurements.
|Case|Split|RTT ms|Loss % each direction|Rate each direction|Sensors|
|---|---|---:|---:|---|---:|
|A|development|20|0|64 kbit/s|20|
|B|development|20|0|10 Mbit/s|100|
|C|heldout|20|0|64 kbit/s|100|
|D|heldout|150|3|1 Mbit/s|40|
C and D must not be used to choose features, weights or fit the model before the final test. Do not alter settings based on results. The existing K3/K8 and K1/K2 data cannot establish bandwidth or load effects by themselves. K4 HTTP raw logs not yet available in the same deadline definition.
From existing Git repo:
```bash
git fetch origin
git worktree add --detach ../iot-k10-validation origin/integration/k10-validation-20261215
cd ../iot-k10-validation
python3 -m py_compile experiments/K10/run_validation.py
sudo python3 experiments/K10/run_validation.py --stage smoke --out results/smoke_k10
zip -r K10_smoke.zip results/smoke_k10
```
Use the same absolute Python venv executable if needed, including for sudo. Smoke A: 3 runs. Submit smoke ZIP to group leader. After acceptance:
```bash
sudo python3 experiments/K10/run_validation.py --stage official --out results/official_k10
zip -r K10_official.zip results/official_k10
```
24 official runs; 28 minutes pure sending+observation plus startup/shutdown, not a guarantee. Use separate machine if concurrent Mininet. Preserve every CSV, PCAP, qdisc, metadata, plan and log; do not discard low delivery. Runner stops on evidence/launch error. If failure, send failed directory and terminal output; do not change code or repeatedly run blindly.
Definitions: deadline2_pct = unique records received within 2s / all sent; bounded latency = mean(min(delay,2s)) with absent records assigned 2s solely for scoring; observed PCAP bytes per sent record = Ethernet frame lengths at r1-eth0 in both directions, not actual physical wire bytes or goodput. Rate and load effects are exploratory (2 repeats). K10 code is derived from K5/K8 runner but has not run on Mininet yet; smoke is mandatory.
