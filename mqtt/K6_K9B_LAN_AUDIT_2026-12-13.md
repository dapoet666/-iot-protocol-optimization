# Kiểm toán kết quả Lân — K6 Mininet & K9b baseline (13/12/2026)

**Nguồn thực tế GitHub `main`:**
- `mqtt/ket_qua_mqtt_K6_lan.zip` (commit `d6cf0cc`, upload 13/12/2026)
- `mqtt/ket_qua_K9b_baseline_lan.zip` (commit `d6cf0cc`)
- Runner trong nhánh `integration/k6-k9b-lan-20261213`.

## K6 — MQTT Plain so với TLS trên Mininet

| Điều kiện | Plain | TLS |
|---|---:|---:|
| MQTT QoS | 1 | 1 |
| Sensor | 20 | 20 |
| Khoảng đo | 60 s | 60 s |
| Bản tin gửi duy nhất | 1200 | 1200 |
| Bản tin nhận duy nhất | 1200 | 1200 |
| Bản ghi phía nhận | 1200 | 1200 |
| Delivery cuối | 100% | 100% |
| Gateway nhận UDP | 1200 | 1200 |
| Gateway MQTT queued | 1200 | 1200 |
| Gateway invalid/publish_errors | 0/0 | 0/0 |
| Số lượt | 1 | 1 |

**Cấu hình mục tiêu**: RTT 20 ms (netem 10ms mỗi chiều), 10 Mbps, WAN loss 0%, 1 bản tin/s/cảm biến. Snapshot qdisc là trước khi chạy, không thay thế RTT thực đo; `index.csv` lưu ý chưa có đo độc lập RTT/băng thông.

PCAP và logs cho cả hai mode có mặt. Tỷ lệ nhận bằng nhau tại điều kiện mạng tốt **không chứng minh TLS không tăng latency/CPU/byte**. Tách kết quả loopback (handshake, CPU/RAM, +22B payload-frame filtered) khỏi Mininet K6; không đưa vào một cột như đo cùng điều kiện.

## K9b — Kiểm thử firewall baseline

- 1 lượt; node `att` trong topology riêng.
- Trước firewall 5/5 probe TCP thành công. Sau firewall 5/5 thành công.
- `firewall_apply.txt` ghi exit 0.
- `after_counters_after.txt`: NEW TCP port 1883 qua chain RATE_LIMIT 5 gói/300B; ACCEPT 5, DROP 0; kết nối hợp lệ vẫn hoạt động.
- Kết quả có PCAP trước/sau; một lần đầu script báo thiếu `iptables`, sau khi cài đã chạy baseline được.
- **Không tạo traffic flood**, do vậy **không chứng minh ngăn flood hay hiệu quả giới hạn ở ngưỡng 15/s và burst 30**. Cần mô tả trung thực là demo cấu hình và đường đi của luật bảo vệ; không dùng các con số này làm tỷ lệ chặn tấn công.

## Quyết định nghiệm thu

- **K6 chức năng Mininet**: đạt mức 1 cặp plain/TLS có log và dữ liệu; đủ để ghi kết quả minh họa, nhưng chưa đủ kết luận thống kê hoặc đo overhead tổng của TLS trên WAN.
- **K9b baseline**: đã chạy, đủ chứng minh firewall lắp đúng và kết nối thường không bị chặn, **chưa hoàn thành bài demo chống flood nếu rubric yêu cầu**.
- Lân không cần chạy lại các trường hợp đã thành công. Nếu cần bổ sung, xác định chính xác phần bắt buộc theo rubric, chỉ giao một lần công việc không thể làm ngoài Mininet.
- Chưa merge runner lên `main`, chưa thay đổi các ZIP gốc.

