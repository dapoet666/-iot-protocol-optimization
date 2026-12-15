# K5/K8 nghiệm thu và K10 pilot — 15/12/2026

K5: K5_official.zip tại commit e1433abb6ee775fc96a41e0660f6426904fa239a; blob 1bbade8f994d3be7d6a8f602abf9883d4f1723ef. Kiểm toán CSV/PCAP/qdisc/CRC 9/9 lượt; 10800/10800 số đo. Xem experiments/K5/official_audit_runs.csv. Không chạy lại.

K8: official_k8.zip do Hiệp gửi qua chat, chưa đồng bộ ZIP này lên Git. 18/18 lượt, 21600 gửi, 20970 nhận trong cutoff. Đã kiểm CRC, CSV, PCAP, qdisc 4 pha và thời điểm phục hồi. Thời gian gián đoạn 10.000–10.060s. Không cần chạy lại. Đây là phục hồi truyền thông, không phải ép tái lập phiên TCP.

| K8 mode | Nhận cutoff (%) | Nhận trong 2s (%) | Nhận số đo mới sau phục hồi TB (ms) |
|---|---:|---:|---:|
| MQTT QoS0 | 100 | 76.78 | 5934.22 |
| MQTT QoS1 | 100 | 71.56 | 8303.03 |
| CoAP NON | 83.14 | 83.14 | 212.75 |
| CoAP CON | 100 | 83.31 | 89.45 |
| HTTP KA | 100 | 80.06 | 3323.66 |
| HTTP New | 99.36 | 84.06 | 1564.18 |

K10 (hướng mới: AI chọn MQTT/CoAP/HTTP offline, Decision Tree, chưa tích hợp vào gateway live): đã chạy pilot Python từ K3/K8, 198 lượt trong bảng đo, 99 lượt được dùng cho ba chế độ cố định MQTT QoS0/CoAP CON/HTTP KA, 4 nhóm mạng độc lập (RTT 20/100/300, blackout 10s), 3 bộ trọng số ứng dụng giả định. 12 ca quyết định tổng hợp, không phải 12 nhóm độc lập. LeaveOneGroupOut; deadline 2s, độ trễ chặn tại 2s tính trên mọi mẫu, byte PCAP/mẫu gửi. Các trọng số deadline/latency/bytes: .75/.20/.05, .50/.30/.20, .35/.15/.50. Nhãn tối ưu theo điểm đo quan sát. Không có nhãn HTTP tối ưu; không huấn luyện được lớp HTTP trong pilot. Kết quả: 10/12 đúng, CoAP cố định cũng 10/12. Điểm trung bình: MQTT .919268, CoAP .935737, HTTP .599473, luật minh họa .922249, tree .935830, oracle .938052. Không chứng minh AI thắng baseline tốt nhất. Chỉ số tái lập được khi chạy từ dữ liệu đã chuẩn bị. Code và dữ liệu pilot đóng gói trong Nhom11_K5_K8_K10_pilot.zip ở chat, chưa upload cả gói vào Git.

Việc tiếp theo: chuẩn hóa dữ liệu K1/K2 v3 và K4 HTTP về cùng deadline/PCAP, thêm điều kiện độc lập với loss/rate/load khác nhau, sau đó kiểm tra heldout. K5 chỉ CoAP nên dùng như bằng chứng batching riêng, K6/K7/K9 giữ nguyên giới hạn. Chưa chỉnh báo cáo/slide, chưa merge main. Không yêu cầu thành viên chạy thêm ở bước chuẩn hóa dữ liệu.
