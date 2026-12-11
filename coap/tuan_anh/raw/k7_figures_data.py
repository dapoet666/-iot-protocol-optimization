#!/usr/bin/env python3
"""Xuat du lieu cho 3 do thi K7 (muc 2.3g)."""
import csv, math
from dataclasses import replace
import numpy as np
import coap_sim as cs

SEEDS = 30
base = replace(cs.Cfg(), ack_timeout=0.4)
BUCKET = 30.0

# ---- Hinh 1: chuoi thoi gian theo bucket 30 s (timeout 0.4 s)
rows = []
for pol in cs.POLICIES:
    nb = int(base.duration / BUCKET)
    its = np.zeros((SEEDS, nb)); cons = np.zeros((SEEDS, nb))
    for si in range(SEEDS):
        _, rec, _ = cs.run_once(base, pol, si + 1, full=True)
        cnt = np.zeros(nb); it = np.zeros(nb); cn = np.zeros(nb)
        for ph, kind, delay, nbytes, att, t in rec:
            b = min(int(t // BUCKET), nb - 1)
            cnt[b] += 1
            if delay is not None and delay <= base.t_d: it[b] += 1
            if kind == "CON": cn[b] += 1
        its[si] = it / cnt; cons[si] = cn / cnt
    for b in range(nb):
        m, h = cs.ci95(its[:, b]); mc, _ = cs.ci95(cons[:, b])
        rows.append(dict(policy=pol, t=int(b * BUCKET + BUCKET / 2), in_time=round(m * 100, 2),
                         ci=round(h * 100, 2), con_share=round(mc * 100, 1)))
with open("fig1_timeseries.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)

# ---- Hinh 2: danh doi byte / toi noi trong han, 2 gia tri timeout
rows2 = []
for to in (2.0, 0.4):
    cfg = replace(cs.Cfg(), ack_timeout=to)
    tb = cs.run_experiment(cfg, SEEDS)
    for pol, m in tb.items():
        rows2.append(dict(timeout=to, policy=pol,
                          bytes=round(m["all.bytes_per_msg"][0], 2), bytes_ci=round(m["all.bytes_per_msg"][1], 2),
                          in_time=round(m["all.in_time"][0] * 100, 2), in_time_ci=round(m["all.in_time"][1] * 100, 2),
                          delivered=round(m["all.delivered"][0] * 100, 2),
                          switches=round(m["switches"][0], 1)))
with open("fig2_tradeoff.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows2[0].keys()); w.writeheader(); w.writerows(rows2)

# ---- Hinh 3: do nhay theo beta (adaptive, timeout 0.4 s)
rows3 = []
for beta in (0.005, 0.01, 0.02, 0.05, 0.1):
    cfg = replace(base, beta=beta)
    up, down, sw, byt, it = [], [], [], [], []
    for si in range(SEEDS):
        s, rec, log = cs.run_once(cfg, "adaptive", si + 1, full=True)
        t_up = [t for t, m in log if m == "CON" and t >= 300]
        t_dn = [t for t, m in log if m == "NON" and t >= 600]
        up.append(t_up[0] - 300 if t_up else float("nan"))
        down.append(t_dn[0] - 600 if t_dn else float("nan"))
        sw.append(s["switches"]); byt.append(s["all.bytes_per_msg"]); it.append(s["all.in_time"] * 100)
    r = dict(beta=beta)
    for k, v in (("lag_up", up), ("lag_down", down), ("switches", sw), ("bytes", byt), ("in_time", it)):
        m, h = cs.ci95(v); r[k] = round(m, 2); r[k + "_ci"] = round(h, 2)
    r["no_switch_up"] = int(np.sum(np.isnan(up)))
    rows3.append(r)
with open("fig3_beta.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows3[0].keys()); w.writeheader(); w.writerows(rows3)
for r in rows2: print(r)
for r in rows3: print(r)