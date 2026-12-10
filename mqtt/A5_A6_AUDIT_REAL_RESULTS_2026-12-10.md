# A5/A6 – Kiểm toán kết quả MQTT K1/K2 (10/12/2026)

Nguồn: `mqtt/ket_qua_thuc_nghiem_mqtt_lan.zip` do Vũ Hoàng Lân upload ngày 10/12/2026. Đây là phân tích lại dữ liệu thực đã thu, **không** phải chạy Mininet mới.

## Phạm vi và chọn tập dữ liệu

ZIP chứa 125 thư mục có `summary.json`: 20 K1 và 105 K2. Dùng 100 lượt chính thức: K1 có QoS 0/1 × 10 lần; K2 gồm loss 0/5/10/20% trên mỗi chiều WAN × QoS 0/1 × 10 lần, thư mục K2 ngày 09–10/12/2026. Loại khỏi tổng hợp 25 lượt K2 cũ/thử nghiệm ngày 03/12/2026 để tránh đếm trùng số thứ tự repeat.

Mỗi lượt chính thức: 20 cảm biến, 60 giây, danh định 1.200 bản tin. Đối chiếu khóa duy nhất `(sensor_id, seq)` giữa 20 `sensor_h*.csv` và `server.csv`. Độ trễ = `recv_epoch_ns - send_epoch_ns`, tính từ sensor đến MQTT subscriber; không phải riêng MQTT. Các giá trị RTT và loss là **tham số cấu hình**, chưa phải RTT/loss WAN thực đo. PCAP có mặt ở toàn bộ 100 lượt chính thức, song chưa kiểm chứng nội dung gói và tính chính xác của cấu hình `tc`.

## K1: kết quả từ CSV gốc

| QoS | Lượt | Bản tin gửi | Nhận duy nhất | Tỷ lệ nhận | Trung bình độ trễ end-to-end | Trung bình p95 của 10 lượt |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 10 | 12.000 | 12.000 | 100% | 16,890 ms | 30,222 ms |
| 1 | 10 | 12.000 | 12.000 | 100% | 14,925 ms | 27,575 ms |

## K2: kết quả tính lại từ CSV gốc

| Loss mỗi chiều WAN | QoS | Lượt | Gửi | Nhận duy nhất | Tỷ lệ nhận | Trung bình độ trễ end-to-end | Trung bình p95 mỗi lượt |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0 | 10 | 12.000 | 12.000 | 100% | 99,927 ms | 147,628 ms |
| 0% | 1 | 10 | 12.000 | 12.000 | 100% | 100,226 ms | 145,416 ms |
| 5% | 0 | 10 | 12.000 | 12.000 | 100% | 196,428 ms | 594,256 ms |
| 5% | 1 | 10 | 12.000 | 12.000 | 100% | 201,377 ms | 610,206 ms |
| 10% | 0 | 10 | 12.000 | 12.000 | 100% | 880,408 ms | 3.470,940 ms |
| 10% | 1 | 10 | 12.000 | 12.000 | 100% | 544,890 ms | 1.924,723 ms |
| 20% | 0 | 10 | 12.000 | 11.457 | 95,475% | 2.686,183 ms | 8.670,714 ms |
| 20% | 1 | 10 | 12.000 | 11.044 | 92,033% | 5.074,617 ms | 8.246,130 ms |

**Lưu ý:** Cột trung bình độ trễ là trung bình của 10 giá trị trung bình mỗi lượt, không phải trung bình trực tiếp tất cả gói. Cột p95 là trung bình của p95 tính riêng từng lượt, không phải p95 gộp. Tỷ lệ nhận được tính bằng tổng số bản tin duy nhất nhận được / tổng bản tin duy nhất gửi đi.

## Sai lệch summary.json và server.csv

Có **7/100 lượt chính thức** mà số hàng nhận trong `summary.json` thấp hơn số hàng thực tế trong `server.csv`, đều thuộc K2 loss 20%:

- QoS 0, repeat 3: 1.197 → 1.200; repeat 10: 1.155 → 1.164.
- QoS 1, repeat 1: 1.075 → 1.096; repeat 4: 819 → 820; repeat 6: 938 → 976; repeat 8: 1.097 → 1.115; repeat 9: 1.188 → 1.200.

Theo `run_mqtt_k2.py`, `summary.json` được tính từ `server.csv` **trước khi** các tiến trình, gồm subscriber, được dừng. Do đó có khả năng file CSV tiếp tục được ghi thêm bản tin nhận muộn sau khi summary đã chốt. Đây là **nguyên nhân khả dĩ, chưa được kiểm nghiệm lại bằng chạy Mininet**. Tính lại từ CSV cuối cùng giúp thống kê nhất quán với bằng chứng được bàn giao, nhưng chưa đồng nghĩa các bản tin nhận sau cửa sổ đo phải được tính theo mọi định nghĩa delivery.

## Hạn chế và việc cần làm

1. Thống nhất định nghĩa thời điểm kết thúc cửa sổ nhận, bổ sung `measurement_cutoff` và chốt subscriber trước khi tạo summary trong các lượt chạy mới.
2. Cân nhắc chạy lại một số lượt K2 loss20 để xác minh các kết quả sau khi sửa runner, đồng thời lưu metadata cấu hình và log tc thực tế.
3. Chưa kết luận QoS 1 kém QoS 0: luồng có đoạn UDP sensor→gateway, thêm độ trễ TCP retransmission và cửa sổ đo có thể chi phối; QoS chỉ áp dụng cho chặng MQTT.
4. Báo cáo đang ở trạng thái **đã có bằng chứng thực nghiệm và thống kê lại, chờ xác minh tiêu chí đo**; không ghi là hoàn tất 100%.
