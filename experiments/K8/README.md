# K8 — Đo phục hồi sau gián đoạn WAN, 6 chế độ MQTT/CoAP/HTTP

Dùng máy Ubuntu/Mininet riêng của nhóm. Từ thư mục repo hiện có, lấy đủ nhánh (không chỉ tải file Python riêng):

```bash
git fetch origin
git worktree add --detach ../iot-k8 origin/integration/k5-k8-20261215
cd ../iot-k8
python3 -m py_compile experiments/run_k5_k8.py experiments/K8/run_k8.py
sudo python3 experiments/K8/run_k8.py --repeats 1 --out results/smoke_k8
```

Nếu dùng Python venv như K3, thay python3 bằng đường dẫn tuyệt đối tới Python venv. Gửi ZIP chạy thử cho nhóm trưởng trước. Sau khi được xác nhận, chạy:

```bash
sudo python3 experiments/K8/run_k8.py --repeats 3 --out results/official_k8
```

Nén toàn bộ thư mục results/official_k8, kể cả log, PCAP, CSV, metadata và FAILED.txt nếu có. Không tự thay cấu hình. Chạy thử 6 lượt; chính thức 18 lượt. Chưa kiểm thử trên Mininet; xem [hướng dẫn chung](../K5_K8_RUNBOOK.md). Chỉ dùng topology Mininet cô lập; đo phục hồi truyền thông, không phải ép tái lập phiên TCP.
