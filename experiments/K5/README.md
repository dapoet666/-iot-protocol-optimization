# K5 — Đo batching CoAP NON (k=1,5,20)

Dùng máy Ubuntu/Mininet riêng của nhóm. Từ thư mục repo hiện có, lấy đủ nhánh (không chỉ tải file Python riêng):

```bash
git fetch origin
git worktree add --detach ../iot-k5 origin/integration/k5-k8-20261215
cd ../iot-k5
python3 -m py_compile experiments/run_k5_k8.py experiments/K5/run_k5.py
sudo python3 experiments/K5/run_k5.py --repeats 1 --out results/smoke_k5
```

Nếu dùng Python venv như K3, thay python3 bằng đường dẫn tuyệt đối tới Python venv. Gửi ZIP chạy thử cho nhóm trưởng trước. Sau khi được xác nhận, chạy:

```bash
sudo python3 experiments/K5/run_k5.py --repeats 3 --out results/official_k5
```

Nén toàn bộ thư mục results/official_k5, kể cả log, PCAP, CSV, metadata và FAILED.txt nếu có. Không tự thay cấu hình. Chạy thử 3 lượt; chính thức 9 lượt. Chưa kiểm thử trên Mininet; xem [hướng dẫn chung](../K5_K8_RUNBOOK.md). K5 đo CoAP riêng, không phải cả ba giao thức.
