# Kiểm toán HTTP của Thành Lâm — 12/12/2026

Nguồn: `main:http/results HTTP.zip` (commit `5ea47f4f83628032aeb0f91bc7e746b4040f03a9`, tác giả `FS1696`), 23,027,206 bytes ZIP. Đã giải nén trực tiếp metadata và các CSV bên trong ZIP và đối chiếu theo khóa duy nhất `(sensor_id, seq)`. **Không dùng số liệu giả lập.**

## Phạm vi

- `results/K1/`: **20** lượt: HTTP keep-alive 10, HTTP new connection 10.
- `results/K2/`: **80** lượt: loss 0/5/10/20% × 2 chế độ × 10 lượt.
- `results/K1_chay_thu/` và `results/K2_chay_thu/`: **10** lượt thử, **không** đưa vào thống kê chính thức.
- Mỗi thư mục chạy chính thức đều có 20 sensor CSV (trừ vấn đề chất lượng dữ liệu mô tả ở dưới), `receive.csv`, `adapter.csv`, `capture.pcap`, `metadata.json`, log tiến trình. PCAP trong ZIP đều có kích thước lớn hơn 24 byte. Chưa phân tích gói bên trong PCAP để kết luận TCP retransmission.

## VẤN ĐỀ NGHIÊM TRỌNG: điều kiện đo HTTP không cùng với MQTT / CoAP

**Đọc trực tiếp `metadata.json` của toàn bộ 100 lượt:**

- **K1:** `rtt_ms: 0`, `rate_limit: null`, `qdisc_applied: false`, `jitter: false`.
- **K2:** `rtt_ms: 0`, `rate_limit: null`, `qdisc_applied: true`, `jitter: false`; `loss_percent_each_direction` nhận giá trị 0/5/10/20.

Đây là **cấu hình do script HTTP ghi lại**, và phù hợp với mã `main:http/run_one.py` cũ. Chưa có snapshot qdisc từ các lượt này, nên không suy đoán mạng thật ngoài thông số cấu hình. Tuy nhiên, rõ ràng **cấu hình mục tiêu trong metadata không giống thí nghiệm MQTT/CoAP**:
- K1 MQTT/CoAP: RTT mục tiêu 20ms; 10Mbps; loss 0%.
- K2 MQTT/CoAP: RTT mục tiêu 100ms; 10Mbps; loss 0/5/10/20% mỗi chiều.
- Các lượt chuẩn MQTT/CoAP có sensor jitter, các lượt HTTP này không bật jitter.

**Kết luận:** KHÔNG dùng giá trị latency, reliability, overhead từ ZIP này để tuyên bố HTTP tốt/xấu hơn MQTT/CoAP trong cùng điều kiện mạng. Đó là so sánh sai phương pháp. Phải chạy kiểm chứng lại với bộ tham số chuẩn, hoặc ghi rõ các bộ kết quả không so sánh trực tiếp.

## Kết quả sơ bộ HTTP theo chính cấu hình cũ (KHÔNG phải so sánh ba giao thức)

Cách tính: `sent_unique` = khóa duy nhất trong 20 file `sensor_h*.csv`, `received_unique` = khóa được tìm thấy trong `receive.csv`; tỷ lệ `received/sent`. Trung bình độ trễ là trung bình của **mean độ trễ từng lượt**. Giá trị này nhạy với các bản tin đợi hàng.

| Scenario | WAN loss target | Mode | Runs | Sent unique | Received matched | End-to-end delivery | Mean run delay (ms) |
|---|---:|---|---:|---:|---:|---:|---:|
| K1 | 0% | keep-alive | 10 | 12,000 | 12,000 | 100% | 135.23 |
| K1 | 0% | new | 10 | 12,000 | 12,000 | 100% | 10.07 |
| K2 | 0% | keep-alive | 10 | 12,000 | 12,000 | 100% | 111.60 |
| K2 | 0% | new | 10 | 12,000 | 12,000 | 100% | 11.67 |
| K2 | 5% | keep-alive | 10 | 12,000 | 7,593 | 63.275% | 10,242.15 |
| K2 | 5% | new | 10 | **11,452** | 4,513 | 39.408% | 16,175.47 |
| K2 | 10% | keep-alive | 10 | 12,000 | 4,629 | 38.575% | 17,325.59 |
| K2 | 10% | new | 10 | 12,000 | 2,074 | 17.283% | 25,687.54 |
| K2 | 20% | keep-alive | 10 | 12,000 | 1,971 | 16.425% | 28,084.10 |
| K2 | 20% | new | 10 | 12,000 | 649 | 5.408% | 28,853.01 |

**Một lượt bất thường phải loại khỏi kết luận chính thức trước khi điều tra:**
`results/K2/loss_5pct_http_new_20261210_174217_016489/`.
Trong các sensor CSV của lượt này chỉ có **652 khóa gửi duy nhất** thay vì 1,200 dự kiến, **16 khóa gửi bị trùng**; server có 297 hàng nhưng **1 khóa nhận không có trong log gửi**. 20 file sensor vẫn có mặt, cho nên phát hiện này không thể sửa bằng việc đếm số file. Đây là dấu hiệu dữ liệu không nhất quán, không nên tính là một lượt hoàn chỉnh.

Trong **99 lượt còn lại**, đã đối chiếu CSV cảm biến và server, không phát hiện khóa gửi trùng, hàng server trùng, khóa server ngoài tập gửi hoặc receive timestamp nhỏ hơn send timestamp; đều có 20 file sensor và 1,200 khóa gửi duy nhất. Đây là kiểm tra **tính toàn vẹn CSV**, không chứng nhận công bằng về điều kiện mạng.

## Mã sửa/được chuẩn bị

- PR #2: `integration/http-k1-k2-20261210`.
- `http/run_one.py` nhánh PR đã sửa K1 sang RTT danh định 20ms + WAN 10Mbps và ghi `qdisc_hg_start.txt` / `qdisc_r1_start.txt`.
- `http/run_http_suite.py` điều phối K1/K2, mỗi cấu hình 10 lượt nếu `--repeats 10`, tự dừng nếu lỗi/thiếu CSV hoặc PCAP, dùng `--jitter`. K2 set RTT 100ms và 10Mbps.
- Trước khi chạy chính thức cần **chạy thử 1 lượt** và kiểm tra metadata + `tc` snapshots để xác nhận script đúng.
- Để tránh đếm trùng, để riêng `--output` của dữ liệu thử và dữ liệu chính thức và lưu bản ZIP cũ làm thí nghiệm sơ bộ.

## Việc phải giao cho người có Mininet

Nếu đề tài cần bảng so sánh ba giao thức trong **cùng** điều kiện K1/K2:
1. Trên nhánh `integration/http-k1-k2-20261210` chạy 1 lượt K1 và 1 lượt K2 (những lệnh dưới đây chạy **tất cả cấu hình 1 lần**). Gửi `metadata.json`, qdisc snapshots, `run.log` nếu có lỗi.
2. Nếu các cấu hình thử được xác minh, chạy `--repeats 10` cho cả K1 và K2; nén ZIP, upload; không cần phân tích thủ công.
3. Bạn/Duy Anh + AI sẽ tự phân tích, kiểm toán, dựng bảng so sánh và viết báo cáo.

Nếu không thể chạy lại đủ 100 lượt, chỉ sử dụng HTTP trong phần giải thích có giới hạn điều kiện mạng khác nhau và KHÔNG khẳng định xếp hạng trực tiếp các giao thức.

**Hạn chế còn lại:** script Python trong PR chưa được chạy thử trên máy Mininet thuộc môi trường của trợ lý; các thông số `metadata.json` là mục tiêu cấu hình, không phải RTT/loss thực đo.
