# MQTT A3/A4/A5 – Hướng dẫn chạy và kiểm chứng

Tài liệu này mô tả **công cụ đã chuẩn bị**, không phải báo cáo đã chạy Mininet.

## Trạng thái tại 29/11/2026

- Mã nguồn MQTT gateway, broker, subscriber: đã có.
- Runner QoS0/QoS1 K1: `mqtt/run_mqtt_k1.py` đã có.
- Bộ phân tích CSV: `mqtt/analyze_mqtt.py` đã có.
- Bằng chứng Mininet thực tế (`server.csv`, `mqtt.pcap`, log đầy đủ): **chưa có trên GitHub**.
- A3/A4/A5 vẫn **Đang**, không thể đánh dấu Xong chỉ từ code.

## Điều kiện môi trường

Ubuntu/Linux VM cài Mininet + Open vSwitch, `mosquitto`, `tcpdump`, `iproute2`, Python 3 và `paho-mqtt>=2,<3`. Không dùng Windows Command Prompt để chạy Mininet.

Một cách thiết lập trên Ubuntu (tùy phiên bản và kho cài đặt):

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch mosquitto tcpdump iproute2 python3 python3-pip python3-venv
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r mqtt/requirements.txt
```

Lưu ý Mininet phải được cài trong cùng Python environment hoặc có thể import được qua `--system-site-packages`; riêng Open vSwitch có thể cần service riêng. Giữ máy ảo cô lập vì `mqtt/mosq.conf` dùng anonymous broker phục vụ phòng lab.

## Chạy thử MQTT K1 (QoS 0 và 1)

Ở **thư mục gốc repository**:

```bash
sudo mn -c
sudo .venv/bin/python mqtt/run_mqtt_k1.py --qos both --repeats 1
```

Runner cần chạy đầy đủ và không được có `FAILED.txt` trong thư mục kết quả. Runner tạo hai lượt QoS tách biệt; không nên coi hai lượt là bằng chứng thống kê đủ mạnh. Muốn lặp nhiều lần, thay `--repeats 1` bằng `--repeats 10` sau khi lần chạy đầu thành công.

Cấu hình *mục tiêu* hiện tại K1: 20 cảm biến, 60 s, 1 tin/s, WAN RTT ~20 ms cấu hình hai chiều, loss 0%, rate 10 Mbps. **Phải tự đo RTT thực tế**; chỉ có cấu hình delay không chứng minh RTT đúng 20 ms.

## Phân tích kết quả thực tế

```bash
.venv/bin/python mqtt/analyze_mqtt.py results/mqtt/K1
```

Tạo `results/mqtt/K1/mqtt_summary.csv` cùng thống kê:
- `sent_unique`, `matched_unique`, `delivery_ratio`;
- `missing_count`, `unexpected_count`, `duplicate_rows`;
- `avg_delay_ms`, `p95_delay_ms`;
- kiểm tra sự tồn tại và dung lượng của PCAP.

Lưu ý: delivery đo **toàn đường UDP sensor → MQTT Gateway → MQTT Subscriber**, không nên quy mọi mất gói cho QoS MQTT. Các giá trị độ trễ được tính từ đồng hồ chung bên trong cùng VM; với thiết bị vật lý khác nhau cần đồng bộ thời gian.

## Tiêu chí đánh dấu Xong

- **A3:** log khởi động thành công, `sensor_h*.csv`, `server.csv`, PCAP, và ghi nhận số bản tin nhận.
- **A4:** ít nhất một chạy hợp lệ QoS 0 và một chạy QoS 1, cùng bảng so sánh; Wireshark cần xác minh gói PUBLISH/PUBACK.
- **A5:** cấu hình K1, số liệu từ thí nghiệm thực tế, file phân tích, xác nhận từ người phụ trách mạng và người phụ trách HTTP/CoAP. Nếu chưa chạy đối chứng, giữ `Đang`.

## Kiểm thử logic không cần Mininet

```bash
python3 -m unittest discover -s mqtt/tests -v
python3 -m py_compile mqtt/run_mqtt_k1.py mqtt/analyze_mqtt.py
```

**Các unit test dùng fixture tổng hợp để kiểm tra thuật toán, không phải kết quả thí nghiệm thật.** Không đưa fixture unit test vào bảng thực nghiệm K1/K2.

## Liên kết các thành viên
- Gia Bảo: `topology/topo.py`, `netem,tbf.py`.
- Thành Lâm: `sensor.py`, `http/run_one.py`, `http/analyze.py`.
- Hoàng Lân: ảnh Wireshark QoS 0/1, `lan_mqtt_tls_toolkit.sh`.

Mọi bản ghi chú này cần đối chiếu với file phân công chính thức nếu nhóm có bản cập nhật riêng.
