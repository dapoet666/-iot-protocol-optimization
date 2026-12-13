# Nhóm 11 — Đối chiếu khoảng trống kỹ thuật (13/12/2026)

**Đã có nguồn kiểm toán:** MQTT K1/K2 100 lượt (main:`mqtt/A5_A6_AUDIT_REAL_RESULTS_2026-12-10.md`); CoAP K1/K2/K7 112 lượt (nhánh này:`coap/AUDIT_LAN_RESULTS_2026-12-10.md`); HTTP K1/K2 100 lượt (main:`results/http_smoke_v3.zip`, 2 phiên bản adapter). Giữ dữ liệu gốc.

| Người | Hạng mục | Kết luận hiện tại | Việc kế tiếp |
|---|---|---|---|
| Duy Anh | MQTT, kết quả, ghép báo cáo | Đã có K1/K2; mismatch 7 summary ở loss20 | Dùng CSV gốc, ghi rõ cutoff và hạn chế |
| Hoàng Lân | MQTT/CoAP và K6/K9 | K1/K2/K7 có dữ liệu; K6/K9 chưa nghiệm thu | **Đã giao** toàn bộ bằng chứng TLS / demo bảo mật |
| Hữu Hiệp | CoAP K1/K2/K7 | Có code và log 112 lượt | AI tự tổng hợp, không chạy lại |
| Tuấn Anh | Packet, DTLS, simulation | Có packet loopback, DTLS loopback và CSV mô phỏng | AI đã phân loại nguồn, loại cột chưa truy nguyên |
| Gia Bảo | topology, K4, firewall | Có code topology; chưa thấy log K4 | **Đã giao** bản K4 10Mbps/64kbps, 20/100 sensor, log, PCAP |
| Thành Lâm | HTTP | Đã có 100 lượt + mã nguồn trên main | Không giao thêm |

Kế hoạch nhóm lịch sử: ưu tiên K1,K2,K4,K7,K6 bản tối thiểu và K9 hai demo; K3/K5 nếu kịp; bỏ K8/replay K9. Đây là quyết định trong kế hoạch nội bộ, **chưa xác minh bằng rubric cuối của giảng viên**.

**Quy tắc nghiệm thu:** phải có dữ liệu gốc/log, cấu hình và KPI đúng; không nhầm Tuấn Anh mô phỏng với Hiệp Mininet; phân biệt HTTP cutoff và MQTT/CoAP eventual; bảo mật loopback chưa đại diện kết quả trên WAN.
