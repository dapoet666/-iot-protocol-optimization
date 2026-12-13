# Nhóm 11 — K6 Mininet và K9b kiểm tra firewall (13/12/2026)

## Phạm vi thực hiện
- **K6 đã chuẩn bị runner thực nghiệm**: so sánh MQTT QoS 1 plain/TLS trên cùng `IoTWanTopo`, 20 cảm biến, mỗi cảm biến 1 bản tin/giây trong 60 giây, RTT danh định 20 ms, loss 0%, 10 Mbps. Mỗi mode ghi sensor CSV, server CSV, gateway/broker log, PCAP, `summary.json`, `index.csv`. Runner không thay đổi thuật toán MQTT, dùng đúng `gw_mqtt_tls.py` và `srv_mqtt_tls.py` trong ZIP của Lân.
- **K9b đã chuẩn bị kiểm tra cơ sở của firewall**: có node `att`, thu PCAP/bộ đếm iptables trước/sau khi áp dụng firewall, thử một số kết nối TCP thông thường ở tần suất thấp. **Không phát traffic flood**; do đó không được tuyên bố là đã kiểm nghiệm khả năng chống flood.
- **Không có dữ liệu Mininet mới** trong commit này: cần Lân chạy trên máy Ubuntu/Mininet thật.

## Các bước trên máy Lân
Mở repo, lấy nhánh `integration/k6-k9b-lan-20261213`. Chạy tuần tự, không chạy hai bài cùng lúc. Chứng chỉ phát hành chỉ để dùng trong lab, không đưa lên GitHub.

```bash
git fetch origin
git switch integration/k6-k9b-lan-20261213
python3 -m py_compile mqtt/run_k6_mininet.py mqtt/run_k9b_firewall_baseline.py
bash mqtt/make_k6_lab_certs.sh "$HOME/group11_k6_private"
sudo python3 mqtt/run_k6_mininet.py --cert-dir "$HOME/group11_k6_private" --repeats 1
sudo python3 mqtt/run_k9b_firewall_baseline.py
```

**Lưu ý:** `sudo python3` phải có Mininet và paho-mqtt; nếu dùng virtualenv thì gọi đúng interpreter venv bằng sudo. Nếu báo thiếu Mosquitto/tcpdump/tc/openssl/iptables/OVS, đó là lỗi thiếu phụ thuộc. Dừng và lưu lỗi, không sửa tùy tiện script và không chạy tiếp hàng loạt.

Sau một lần chạy K6 cho cả plain/TLS có `status=OK`, và kiểm chứng hai thư mục đo + PCAP hợp lệ, mới cân nhắc tăng `--repeats`; kết quả repeat chỉ được tổng hợp sau kiểm toán. Không lặp lại chỉ để đạt kết quả đẹp.

K6 **cần đúng** ba file trong `--cert-dir`: ca.crt, server.crt, server.key; script tạo bộ chứng chỉ đồng nhất có SAN IP 10.0.3.2 nếu Lân không còn bộ cũ. Không sử dụng khóa từ bộ CA khác. Không tắt kiểm tra chứng chỉ.

## Gói bàn giao
- K6: nén riêng toàn thư mục `results/mqtt/K6` chứa `index.csv`, từng lần đo, 20 CSV sensor, CSV server, log, PCAP, snapshot qdisc.
- K9b: `results/K9b_baseline/` gồm các PCAP/counters/probe JSON/summary.
- Chỉ gửi các file kết quả. **Không bao gồm server.key / ca.key**.

## Các vấn đề phương pháp cần giữ trong báo cáo
1. K6 loopback trước đây và K6 Mininet mới là hai môi trường khác nhau; không nối trực tiếp các kết quả như cùng một phép đo.
2. TLS overhead +22 byte/tin trong log cũ là một dạng đếm gói đã lọc theo điều kiện cụ thể, không phải chi phí tổng TLS phiên gồm handshake; tổng IP bytes trong log cũ 2544 plain / 8859 TLS.
3. `firewall.sh` có rate-limit kết nối TCP mới 15/sec, burst 30. Thử 5 kết nối cách nhau 1 giây **không** kích hoạt giới hạn này; kết quả chỉ chứng minh connectivity/firewall baseline, không chứng minh chống flood.
4. Nếu cần thí nghiệm chịu tải cao, phải có phê duyệt và kế hoạch an toàn riêng; không suy diễn từ bài test baseline.

## Tình trạng
- **Đã chuẩn bị code** trên nhánh tích hợp, chưa merge main.
- **Chưa chạy thực nghiệm Mininet** ở máy trợ lý. Cần Lân chạy và cung cấp kết quả.
- Nếu bộ chứng chỉ hiện có không có SAN IP 10.0.3.2, runner sẽ dừng thay vì vô hiệu hóa TLS verification.
