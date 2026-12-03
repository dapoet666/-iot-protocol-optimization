# A7 – Kiểm kê sản phẩm và dữ liệu nhóm 11 (03/12/2026)

**Phạm vi:** Chỉ kiểm tra cây file trên nhánh `main` và trạng thái bảng Google Sheets. Danh mục này **không xác nhận các thí nghiệm đã chạy thành công**. Dữ liệu đã gửi riêng qua Zalo/Drive hoặc không commit lên GitHub không được tính.

## 1. Các thành phần đã hiện diện trên GitHub

| Nhóm phụ trách | Sản phẩm đang có | Đánh giá |
|---|---|---|
| Duy Anh – MQTT | `mqtt/gw_mqtt.py`, `srv_mqtt.py`, `mosq.conf`, `run_mqtt_k1.py`, `run_mqtt_k2.py`, `analyze_mqtt.py`, unit tests và runbook | Mã nguồn/công cụ, **chưa có bằng chứng thực nghiệm K1/K2** |
| Hoàng Lân – QoS/TLS | `lan_mqtt_tls_toolkit.sh`, `bang_doi_chieu_MQTT_QoS0.xlsx`, ảnh Wireshark QoS0/QoS1 | Có ảnh và công cụ, chưa xác minh điều kiện chụp hay dữ liệu thô |
| Gia Bảo – mạng | `topology/topo.py`, `netem,tbf.py`, `topology/firewall.sh` | Có cấu hình topology/WAN/firewall, chưa thấy log ping/routing/K3/K4 hợp lệ |
| Thành Lâm – sensor/HTTP | `sensor.py`, `http/http_adapter.py`, `http/http_server.py`, `http/run_one.py`, `http/analyze.py` | Có mã, chưa thấy thư mục `results/` ghi kết quả thực nghiệm |
| Hữu Hiệp – CoAP/K7 | Chưa thấy thư mục `coap/`; có `k7_summary.csv` ở gốc | `k7_summary.csv` **chưa đủ truy nguyên nguồn**, không được nhận là thí nghiệm K7 hoàn chỉnh |
| Tuấn Anh – CON/NON/DTLS | Chưa thấy sản phẩm CoAP/DTLS tách riêng | Cần đối chiếu nơi bàn giao thực tế |

## 2. Khoảng trống phải bổ sung để chốt A7

- K1: CSV gửi/nhận của MQTT/HTTP/CoAP, PCAP, metadata kịch bản, log tiến trình, xác minh điều kiện mạng và số lần lặp.
- K2: QoS0/QoS1 tại các mức loss 0/5/10/20%, log/PCAP, thống kê delivery/delay, chạy đối chứng cùng cấu hình.
- K3: đo RTT và log theo 20/100/300 ms.
- K4: log/PCAP và thống kê của 10 Mbps so với 64 kbps.
- K6: cấu hình/certification test an toàn, số liệu TLS/DTLS thực tế và định nghĩa overhead.
- K7: `state.csv`, log chuyển chế độ, dữ liệu gốc và cách sinh `k7_summary.csv`.

Các ảnh Wireshark và `k7_summary.csv` được ghi nhận là **file hiện diện**, không được gán số liệu hay trạng thái thử nghiệm thành công nếu thiếu nguồn gốc.

## 3. Quy tắc nghiệm thu

1. Mỗi phép thử có `metadata.json` / thông số điều kiện mạng, công cụ chạy và timestamp.
2. Có log gửi `sensor_h*.csv`, log nhận, và PCAP liên quan. Không dùng test fixture/số liệu sinh giả làm số liệu báo cáo.
3. Có file phân tích summary với số mẫu, số lần lặp, định nghĩa mẫu số và điều kiện so sánh.
4. Các thành viên đối chiếu lẫn nhau, sau đó nhóm trưởng mới đánh dấu các mốc thực nghiệm Xong.

## 4. Công cụ bổ sung ngày 03/12

- `mqtt/run_mqtt_k2.py`: tự động hóa K2 (mức mất gói 0, 5, 10, 20%; QoS0 và QoS1), cần chạy trên Mininet thật.
- `mqtt/analyze_mqtt.py`: phân tích kết quả có log thực nghiệm (đã tồn tại từ 29/11).
- `mqtt/run_mqtt_k1.py`: tự động hóa K1 (đã tồn tại từ 27/11).

### Chạy thử (Ubuntu Mininet có đủ gói)

```bash
sudo .venv/bin/python mqtt/run_mqtt_k2.py --qos both --losses 0,5,10,20 --repeats 1
.venv/bin/python mqtt/analyze_mqtt.py results/mqtt/K2
```

Khi chạy thành công một lượt, tăng số lần lặp theo kế hoạch thực nghiệm. Runner xác minh CSV gửi/nhận và PCAP hiện diện, nhưng cần kiểm tra thêm RTT thực đo và thống kê so sánh. `--losses` đặt mất gói **mỗi chiều**, nên xác suất mất gói hai chiều không bằng trực tiếp giá trị này.

**Kết luận A7:** đã có *danh mục kiểm kê* và xác định được file thiếu, nhưng **chưa có danh mục dữ liệu thực nghiệm hoàn chỉnh**. Giữ trạng thái **Đang**.
