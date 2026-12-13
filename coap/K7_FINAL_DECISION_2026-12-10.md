# Quyết định kỹ thuật K7 của nhóm 11 (10/12/2026)

**Trạng thái:** chốt giữ nguyên phiên bản `coap_adapter.py` đã được đo trong ZIP của Lân. **Không yêu cầu Hiệp chạy lại toàn bộ K1/K2/K7.** Đây là quyết định giới hạn phạm vi trước buổi thuyết trình, không phải tuyên bố thuật toán đã tối ưu toàn diện.

## Bằng chứng đã có

- ZIP thực nghiệm `ket_qua_thuc_nghiem_coap_lan.zip`, nhánh `CoAP`, chứa 20 lượt K1, 80 lượt K2 và 12 lượt K7 chính thức, log cảm biến, server, gateway, PCAP và thông số cấu hình. Xem `coap/AUDIT_LAN_RESULTS_2026-12-10.md`.
- 3 lượt × 4 chính sách K7 thật: `non`, `con`, `adaptive`, `adaptive_batch`; pha 60s loss 1% → 60s loss 15% → 60s loss 1% trên mỗi chiều WAN.
- Phân tích trạng thái dưới đây rút từ `state.csv` và `phases.csv` của **sáu lượt thích ứng**. Có thể tái tạo bằng `python3 coap/analyze_k7_states.py ket_qua_thuc_nghiem_coap_lan.zip --output k7_state_phase_audit.csv`. Bảng chi tiết: `coap/analysis/k7_state_phase_audit.csv`.

## Số lần chuyển trạng thái theo từng pha (cộng 3 lượt)

| Chính sách | Pha 1: 1% loss | Pha 2: 15% loss | Pha 3: 1% loss |
|---|---:|---:|---:|
| adaptive | 12 | 12 | 13 |
| adaptive_batch | 10 | 3 | 14 |

**Thời gian trung bình gateway ở trạng thái `bad` trên mỗi pha 60s:**

| Chính sách | Pha 1 (tốt) | Pha 2 (xấu) | Pha 3 (tốt trở lại) |
|---|---:|---:|---:|
| adaptive | 20.22s | 39.57s | 20.39s |
| adaptive_batch | 16.77s | 55.64s | 24.54s |

Một lượt `adaptive_batch` còn chuyển trạng thái **sau khi pha đo cuối kết thúc** trong giai đoạn xả/drain. Không cộng chuyển trạng thái ngoài cửa sổ đo vào các bảng theo pha; nếu dùng số tổng toàn log, phải giải thích sự khác nhau.

## Diễn giải có thể bảo vệ trước giảng viên

1. Các cấu hình `loss=1%` và `loss=15%` là mức suy hao WAN được **thiết lập**, không phải ước lượng tuyệt đối từ ACK.
2. Gateway `coap_adapter.py` dùng EWMA mẫu timeout/ACK để đổi `good` ↔ `bad` theo ngưỡng `hi=0.10`, `lo=0.03` và thời gian giữ 10s. **Mất ACK, timeout, retransmission** có thể làm tín hiệu khác mất gói một chiều thực tế. Bởi vậy còn nhiều lần bật `bad` trong các pha 1% nominal loss. Đây là hạn chế chuyển trạng thái/chưa ổn định, không phải bằng chứng Mininet cấu hình sai.
3. `adaptive_batch` ở pha xấu giữ trạng thái `bad` lâu hơn `adaptive` và chuyển ít lần hơn ở pha 2, nhưng ở pha mạng hồi phục vẫn có switching. Không đủ bằng chứng quy kết nhân quả chỉ từ 3 lượt.
4. **Tỷ lệ nhận K7:** NON 94.463%, CON 100%, adaptive 98.185%, adaptive_batch 99.398%. **Tỷ lệ nhận trong hạn 2 giây trên tất cả bản tin gửi:** NON 94.463%, CON 94.111%, adaptive 94.278%, adaptive_batch 94.463%. Giá trị đo này nhấn mạnh đánh đổi độ tin cậy/độ trễ, không có chính sách nào thắng tuyệt đối.
5. So sánh **CoAP live K7** với mô phỏng Tuấn Anh: mô phỏng dùng `always_non, always_con, threshold, adaptive`; live dùng `non, con, adaptive, adaptive_batch`. Chỉ ghép tên tương ứng khi logic cùng định nghĩa. `threshold` mô phỏng **không** thay thế cho `adaptive_batch` thực tế.
6. CoAP `measure_coap.py` và DTLS `measure_dtls.py` của Tuấn Anh đo loopback; không được đưa vào bảng như thể đo DTLS trên WAN/Mininet. Các cột `switches_p5*` chưa xác minh nguồn ở biểu đồ beta được **loại khỏi luận điểm chính**.

## Quyết định phân công

- **Duy Anh + trợ lý:** nhận toàn bộ trách nhiệm tổng hợp, xử lý, kiểm tra, lập luận, báo cáo, đồ thị, chú thích và trả lời Q&A về CoAP/K7 hiện tại. Không yêu cầu Hiệp viết lại phần giải thích này.
- **Hiệp:** **không có tác vụ thực nghiệm bắt buộc mới** ở thời điểm chốt. Chỉ cần phối hợp nếu nhóm chủ động thay đổi yêu cầu hoặc phát hiện lỗi không giải quyết được bằng log/code.
- **Tuấn Anh:** không bắt buộc dựng lại biểu đồ nếu báo cáo chỉ sử dụng những cột có nguồn kiểm chứng. Phần kiểm thử DTLS trên WAN chỉ phát sinh nếu giảng viên/đề cương **thực sự bắt buộc**.
- **Lân:** không chạy lại CoAP chỉ vì gateway chuyển trạng thái nhiều lần: đó là một kết quả cần được báo cáo.

## Nếu muốn nâng chất lượng sau khi đóng băng số liệu

Có thể thiết kế một biến thể K7 mới (thời gian giữ dài hơn, hiệu chỉnh EWMA/probe, ngưỡng `hi/lo`) và chạy riêng các lượt **A/B được đo lại**. Không được áp số liệu từ gateway cũ để tuyên bố biến thể mới tốt hơn. Đây là cải tiến tùy chọn, **không chặn việc hoàn tất báo cáo hiện tại**.
