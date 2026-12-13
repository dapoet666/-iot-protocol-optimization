# Nhóm 11 — Chốt phần Hiệp / Tuấn Anh (13/12/2026)

**Nguồn:** `coap/AUDIT_LAN_RESULTS_2026-12-10.md`, `coap/K7_FINAL_DECISION_2026-12-10.md`, `coap/analysis/k7_state_phase_audit.csv`, `coap/tuan_anh/raw/`. Đã có dữ liệu; không chạy lại Mininet trong bước tổng hợp này.

## CoAP CON/NON (Hiệp)
K1: NON 12.000/12.000, delay trung bình các lượt 11,385 ms; CON 12.000/12.000, 11,209 ms. Ở K2 loss 20% mỗi chiều WAN, NON 9.521/12.000 = 79,342% và 51,340 ms; CON 11.981/12.000 = 99,842% và 799,337 ms. Kết luận được hỗ trợ: CON nâng độ tin cậy cuối cùng nhờ xác nhận/truyền lại, nhưng có đánh đổi độ trễ; không khẳng định vượt trội ở mọi KPI.

## K7 live (Hiệp)
Mỗi chính sách chạy 3 lượt; mỗi lượt ba pha 60 giây loss 1% → 15% → 1% theo mỗi chiều WAN.

| Chính sách | Gửi | Nhận cuối | Delivery cuối | Trong deadline 2s / gửi | Độ trễ TB các lượt |
|---|---:|---:|---:|---:|---:|
| NON | 10.800 | 10.202 | 94,463% | 94,463% | 51,064 ms |
| CON | 10.800 | 10.800 | 100% | 94,111% | 242,141 ms |
| adaptive | 10.800 | 10.604 | 98,185% | 94,278% | 191,455 ms |
| adaptive_batch | 10.800 | 10.735 | 99,398% | 94,463% | 265,081 ms |

Gateway dùng EWMA từ timeout/ACK và ngưỡng hi=0,10; lo=0,03; dwell 10s. Theo ba lượt, số chuyển trạng thái theo pha của adaptive = 12/12/13; adaptive_batch = 10/3/14. TB thời gian ở trạng thái bad mỗi pha lần lượt adaptive = 20,22/39,57/20,39 giây; adaptive_batch = 16,77/55,64/24,54 giây. Những chuyển trạng thái ở pha 1% là hạn chế được ghi nhận, không sửa kết quả sau đo. Một chuyển trạng thái của adaptive_batch xảy ra sau khi K7 kết thúc, không cộng vào theo pha.

## Kiểm chứng và mô phỏng (Tuấn Anh)
- Loopback `coap_packets_result.txt`: CON POST 47 B + ACK 34 B = 81 B / 2 gói; NON có phản hồi cũng 81 B / 2 gói; NON No-Response 50 B / 1 gói. Không gán là overhead đo trên Mininet.
- `dtls_result.txt` là DTLS 1.2 loopback. ApplicationData ở ~974–984 ms **không** chứng minh handshake mất 1 giây: kịch bản có khoảng dừng trước gửi ứng dụng.
- Mô phỏng CSV chính sách `always_non`, `always_con`, `threshold`, `adaptive`; **khác** bốn chính sách live `non`, `con`, `adaptive`, `adaptive_batch`. Không ghép threshold với adaptive_batch.
- Fig2 mô phỏng deadline 2s: always_non 47,00 byte/94,30% delivered; always_con 89,82 byte/100%; threshold 66,85 byte/99,15%; adaptive 65,26 byte/98,73%. Đây không phải dữ liệu WAN.
- Fig3: cột `switches_p5`, `switches_p5_ci` không tái tạo được từ script được bàn giao; loại khỏi luận điểm chính.

## Giới hạn cần nói khi báo cáo
1. K7 chỉ có 3 lượt/chính sách, không suy rộng sang mọi mạng.
2. MQTT/CoAP audit dùng tỷ lệ nhận cuối từ CSV; HTTP có tỷ lệ nhận trong cửa sổ đo, không xếp hạng trực tiếp như cùng cách định nghĩa.
3. Chưa xác nhận đầy đủ K4/K6/K9; đã giao Lân và Gia Bảo cung cấp bằng chứng. Không đánh dấu đạt nếu chỉ có code/chụp ảnh.
4. Không yêu cầu Hiệp hoặc Tuấn Anh chạy lại những phép đo đã có dữ liệu đủ dùng.

*Các biểu đồ/CSV phụ trợ, phần diễn giải báo cáo hoàn chỉnh và Q&A đã được bàn giao riêng trong tệp ZIP ngày 13/12/2026.*
