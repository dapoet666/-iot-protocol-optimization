# K5 và K8 — hướng dẫn chạy bổ sung (15/12/2026)

Quyết định mới của nhóm: giữ K5 mô hình làm phần đối chiếu, bổ sung thực nghiệm K5; đưa K8 trở lại phạm vi. Không thay đổi dữ liệu K1–K4, K6, K7, K9. Không merge main. Mọi phép thử chỉ chạy trên topology Mininet riêng của nhóm, không tác động mạng thật bên ngoài.

## Cấu hình chốt thử nghiệm

- 20 cảm biến; 10 byte/mẫu; 1 mẫu/s/cảm biến, có jitter; 60 giây/cảm biến; 10 giây quan sát thêm sau khi cảm biến cuối cùng kết thúc.
- RTT danh định 20ms, băng thông 10Mbps mỗi chiều. Kiểm tra qdisc và log, không gọi RTT danh định là RTT thực đo.
- K5: CoAP NON cố định, k=1/5/20, max-wait 1s, loss 0%. Đây là thực nghiệm riêng cho CoAP; không tuyên bố đã đo batching MQTT/HTTP. Mô hình K5 cũ sử dụng một luồng 1 mẫu/s và header 51B giả định; không đồng nhất với tải 20 mẫu/s hoặc kích thước CoAP thực đo.
- K8: MQTT QoS0/QoS1, CoAP NON/CON, HTTP Keep-alive/New; k=1; sau khi khởi động toàn bộ cảm biến, đợi 20s, đặt mất gói 100% ở cả hai chiều WAN của topology riêng trong 10s, sau đó trở về 0% và quan sát đến hết thời gian đo + 10s. Ghi lại timestamp áp dụng/khôi phục thực tế. Đây là gián đoạn truyền thông có kiểm soát, không cưỡng chế ngắt phiên TCP hay dừng broker, nên không phải phép đo thời gian TCP handshake/reconnect. Các gateway giữ hành vi của bản cũ (HTTP 8 worker, queue 4096, timeout 10s, MQTT keepalive 60s, CoAP chính sách hiện tại).
- 9 cấu hình/lượt sweep, 1 lần chạy thử rồi 3 lần lặp chính thức nếu hợp lệ. Có thể tăng lên 10 nếu thời gian cho phép, không trộn smoke với chính thức.

## Một người chạy cả hai kịch bản

Dùng máy Ubuntu/Mininet đã chạy K3. Tạo worktree riêng từ repo hiện có để không ghi đè code cũ (chọn một thư mục chưa tồn tại):

```bash
git fetch origin
git worktree add --detach ../iot-k5-k8 origin/integration/k5-k8-20261215
cd ../iot-k5-k8
python3 -m py_compile experiments/run_k5_k8.py
sudo python3 experiments/run_k5_k8.py --scenario both --repeats 1 --out results/smoke_k5_k8
```

Nếu dùng venv đã cài mininet/paho-mqtt như K3, thay python3 trong cả hai lệnh bằng đường dẫn tuyệt đối tới Python venv đó. Không cài lại môi trường nếu đã hoạt động.

Sau khi kiểm tra smoke 9/9 OK, gửi ZIP smoke cho nhóm trưởng kiểm tra trước khi chạy chính thức:

```bash
sudo python3 experiments/run_k5_k8.py --scenario both --repeats 3 --out results/official_k5_k8
```

Nén nguyên thư mục results/official_k5_k8, gồm plan.json, index.csv và tất cả thư mục từng lượt. Giữ file lỗi nếu có; runner dừng khi lỗi, không tự xóa dữ liệu. Đừng tự sửa gateway/topology để làm kết quả đẹp. Nếu cần chẩn đoán riêng: --scenario K5 hoặc --scenario K8 và --only mqtt/coap/http.

## Chỉ số và nghiệm thu

- K5: tổng frame bytes trên PCAP WAN (hai chiều, không tính header file PCAP), byte/mẫu gửi và byte/mẫu nhận, kích thước lô thực tế (do max-wait có thể xả lô thiếu), thời gian chờ tại gateway từ t_in tới t_tx, delay đầu-cuối, p95 và tỷ lệ nhận.
- K8: thời gian đến bản tin đầu tiên bất kỳ sau khi WAN phục hồi; thời gian đến bản tin mới đầu tiên (mẫu được sinh sau phục hồi); tỷ lệ nhận cuối theo cửa sổ đo của mẫu sinh trước/trong/sau gián đoạn; số mẫu sinh trong gián đoạn chưa nhận khi hết cửa sổ. Bản tin đến từ backlog không đồng nghĩa luồng mới đã phục hồi. Nếu không nhận mẫu mới, báo censored, không ghi thời gian giả hoặc 0. Chỉ so sánh theo cửa sổ quan sát chung, không kết luận giao thức tuyệt đối.
- Đủ 1200 khóa gửi duy nhất/lượt, khóa nhận khớp khóa gửi, CSV/PCAP, qdisc và log quá trình. Tỷ lệ nhận thấp hoặc phục hồi chậm vẫn là kết quả hợp lệ nếu bằng chứng đủ.
- Chưa kiểm thử trực tiếp trên Mininet trong phiên chuẩn bị code này. Bắt buộc chạy thử trước. Thời gian đo tối thiểu 9×70s smoke + 27×70s chính thức, chưa tính khởi tạo/đóng tiến trình hoặc xử lý lỗi.
