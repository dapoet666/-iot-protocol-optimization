# K10 offline expanded — 15/12/2026

Direction fixed: offline Decision Tree chooses MQTT QoS0 / CoAP CON / HTTP keep-alive; not a live AI gateway. K1–K9 retained within their audited scope. K5 9/9 runs, 10800/10800 samples. K8 18/18 runs, 21600 sent, 20970 by cutoff. K8 original binary supplied in chat: official_k8.zip, 3310482 bytes, SHA256 5874b985a6192da533b9e149b76da2235360c2598a889d8c0e0103ec169430d6. Audit CSV/summary already on integration/k5-k8-20261215/experiments/K8; original binary NOT uploaded.

Recomputed 300 K1/K2 official runs from raw MQTT, CoAP and HTTP v3 ZIPs with common per-sample 2s deadline, bounded latency and PCAP frame totals. Per-run CSVs in integration/k5-k8-20261215/experiments/K10/k1_k2_{mqtt,coap,http}_common_metrics.csv; aggregated k1_k2_condition_metrics.csv at commit 0a0f85986ca14c83f43fa4376ec91dc75d704ffd. Re-ran K3/K8 extraction from raw supplied ZIPs. Total 498 runs, 597600 sent; 249 runs from representative modes; 7 independent condition groups, 21 aggregate decision cases (3 profiles). Zero-loss RTT20/100 conditions shared across K1/K2/K3 grouped together. K4 not used due missing raw HTTP common-deadline data and CoAP mode mismatch. K5/K6/K7/K9 separate goals.

Primary score: w_deadline*delivery_within_2s + w_delay*(1-bounded_delay_ms/2000). Three illustrative weights (.8,.2),(.5,.5),(.2,.8); missing record assigned 2000 ms ONLY for bounded score. Historical PCAP byte cost used in separate sensitivity analysis, not claimed as total physical network cost. Oracle score-optimal observed label among fixed modes. DecisionTreeClassifier max_depth=3, random_state=42; sklearn 1.8.0. LeaveOneGroupOut by network condition; full-development tree only demo. Rule baseline specified in local code. Results repeated exactly, evaluation.csv and metrics.json byte-identical on rerun.

| Baseline | Primary mean score /100 | Correct /21 |
|---|---:|---:|
| Fixed MQTT | 85.635251 | 1 |
| Fixed CoAP | 91.346472 | 17 |
| Fixed HTTP | 55.670770 | 3 |
| Rule | 90.688864 | 8 |
| Decision Tree | 79.439336 | 14 |
| Oracle hindsight | 91.814230 | 21 |

Primary labels 17 CoAP, 3 HTTP, 1 MQTT; 7 near ties (margin <.01). Sensitivity with original byte proxy weights: tree 89.542378 and 12/21; fixed CoAP 91.233166 and 13/21. Neither proves AI superiority. Bandwidth, payload and sensor count constant in existing groups. No external held-out result yet.

Predeclared extra Mininet A/B development; C/D external heldout, 24 official runs plus smoke 3. Do not tune on C/D. Runner and runbook in this branch; not executed on Mininet yet. Offline audit/model/demo code, joblib, CSV, 3 images, verification log and unchanged raw K8 are delivered as local package Nhom11_K10_offline_va_K8_goc.zip, SHA256 30b7a3c920c75a7d5189c94530eba22c953b03084a8891a6d23a683a1acd7d8f; that package is NOT uploaded to Git. Word/PPT replacement modules prepared; final full report/deck pending heldout audit. No additional K1–K9 Mininet runs required.
