#!/usr/bin/env python3
"""Thống kê nhanh từ log adapter + log server (kiểm tra dữ liệu trước khi dùng analyze.py của Lâm).
Ghép theo (sid, seq). Trễ đầu-cuối = recv_ts (server) - t_in (adapter nhận từ cảm biến).
  python3 quick_stats.py adapter_coap.csv server_coap.csv [--window 10]
"""
import argparse, csv, statistics as st
from pathlib import Path


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else float("nan")


def summarize(rows, recv):
    sent = len(rows)
    lat = [recv[k] - t for k, t in rows if k in recv]
    got = len(lat)
    return sent, got, (got / sent if sent else float("nan")), lat


ap = argparse.ArgumentParser()
ap.add_argument("adapter")
ap.add_argument("server")
ap.add_argument("--window", type=float, default=0, help="chia theo cửa sổ n giây (K7)")
ap.add_argument("--sensors-dir", type=Path, help="tùy chọn: đối chiếu đầy đủ dữ liệu sensor_h*.csv")
a = ap.parse_args()

recv = {}
for r in csv.DictReader(open(a.server)):
    recv.setdefault((r["sid"], r["seq"]), float(r["recv_ts"]))
rows = [((r["sid"], r["seq"]), float(r["t_in"])) for r in csv.DictReader(open(a.adapter))]
rows.sort(key=lambda x: x[1])
if not rows:
    raise SystemExit("log adapter rỗng")

sent, got, ratio, lat = summarize(rows, recv)
print(f"Tổng: gửi {sent}, tới {got}, tỉ lệ giao {ratio:.3f}")
if a.sensors_dir:
    sensor_files = sorted(a.sensors_dir.glob("sensor_h*.csv"))
    if not sensor_files:
        raise SystemExit(f"Không có sensor_h*.csv trong {a.sensors_dir}")
    sensor_keys = set()
    for path in sensor_files:
        with path.open(newline="") as handle:
            reader = csv.DictReader(handle)
            for item in reader:
                sensor_keys.add((item["sensor_id"], item["seq"]))
    recv_keys = set(recv)
    adapter_keys = {key for key, _ in rows}
    print(f"Sensor thực gửi: {len(sensor_keys)}; adapter nhận: {len(sensor_keys & adapter_keys)}; "
          f"server nhận: {len(sensor_keys & recv_keys)}; "
          f"tỷ lệ end-to-end: {len(sensor_keys & recv_keys) / len(sensor_keys):.3f}" if sensor_keys
          else "Sensor CSV rỗng: không tính được tỷ lệ end-to-end")
if lat:
    print(f"Trễ (s): TB {st.mean(lat):.3f}  trung vị {st.median(lat):.3f}  p95 {pct(lat, .95):.3f}  max {max(lat):.3f}")
if a.window:
    t0 = rows[0][1]
    print(f"\n{'cửa sổ(s)':>10} {'gửi':>6} {'tới':>6} {'tỉ lệ':>6} {'trễ TB':>8} {'p95':>8}")
    i = 0
    while i * a.window <= rows[-1][1] - t0:
        w = [x for x in rows if i * a.window <= x[1] - t0 < (i + 1) * a.window]
        s, g, r, l = summarize(w, recv)
        if s:
            print(f"{i*a.window:>5.0f}-{(i+1)*a.window:<4.0f} {s:>6} {g:>6} {r:>6.2f} "
                  f"{(st.mean(l) if l else float('nan')):>8.3f} {pct(l,.95):>8.3f}")
        i += 1
