# PHẦN BÁO CÁO NHÁP – MQTT (A8)
**Nhóm 11 – Đề tài 4: Nghiên cứu, so sánh và tối ưu hóa hiệu năng các giao thức IoT (MQTT, CoAP, HTTP) thích ứng theo điều kiện đường truyền**  
**Người phụ trách:** Phạm Duy Anh  
**Ngày:** 06/12/2026  
**Tình trạng tài liệu:** Bản thảo nội dung kỹ thuật dựa trên mã nguồn hiện có. Các phần kết quả thực nghiệm chưa được đo phải được điền bằng dữ liệu thật trước khi nộp báo cáo cuối.

## 1. Mục tiêu nghiên cứu MQTT

Nhóm triển khai MQTT trong mô hình IoT giả lập nhằm đo lường cách thức chuyển tiếp dữ liệu cảm biến qua một gateway tới server trong các điều kiện mạng khác nhau. Mục tiêu của phần MQTT là: (i) xây dựng đường truyền cảm biến–gateway–broker–subscriber; (ii) so sánh QoS 0 và QoS 1; (iii) đo tỷ lệ bản tin nhận, độ trễ và các chỉ tiêu gói tin; (iv) cung cấp dữ liệu có thể đối chiếu với HTTP và CoAP trong cùng topology và cùng các điều kiện thí nghiệm.

Đặc điểm quan trọng: MQTT trong hệ thống được dùng cho chặng **gateway → server**. Chặng cảm biến → gateway dùng **UDP 10 byte**, nên chất lượng end-to-end còn chịu ảnh hưởng của chặng UDP, không chỉ riêng MQTT.

## 2. Kiến trúc hệ thống

### 2.1. Luồng dữ liệu

```text
h1...hN (sensor.py)
   | UDP/5000; payload 10 byte
   v
s1 (LAN 10.0.1.0/24)
   |
   v
hg (10.0.1.1/24; WAN 10.0.2.1/24)
   | gw_mqtt.py -> MQTT PUBLISH (QoS 0 / QoS 1)
   v
r1 (10.0.2.2/24; 10.0.3.1/24)
   |
   v
server (10.0.3.2/24)
   | Mosquitto broker TCP/1883
   v
srv_mqtt.py (subscribe f1/s1/t) -> server.csv
```

Topology nằm tại `topology/topo.py`, tạo switch LAN, 10–100 cảm biến, gateway `hg`, router `r1` và server. Phiên bản topology trên nhánh `main` còn có một host `att` trên LAN, nhưng host này **không tham gia luồng đo MQTT bình thường**. Các tuyến tĩnh từ LAN tới server được runner cấu hình trong các node tương ứng.

### 2.2. Định dạng bản tin

Cảm biến gửi một bản tin nhị phân gồm **10 byte** theo big-endian (`struct.Struct("!HIf")`):

| Trường | Kiểu | Dung lượng | Ý nghĩa |
|---|---|---:|---|
| `sensor_id` | unsigned 16-bit | 2 byte | Mã cảm biến |
| `seq` | unsigned 32-bit | 4 byte | Số thứ tự bản tin |
| `value` | float32 | 4 byte | Giá trị cảm biến mô phỏng |

`sensor.py` hỗ trợ mặc định 60 giây, mỗi giây một bản tin/cảm biến. Với 20 cảm biến, số tin *dự kiến gửi* là **20 × 60 = 1.200**, không phải số đo được. Gateway kiểm tra payload phải dài 10 byte và chuyển tiếp nguyên bytes trong MQTT PUBLISH tới topic `f1/s1/t`. Subscriber giải mã và ghi `sensor_id,seq,recv_epoch_ns` vào `server.csv`.

Các file cảm biến ghi `sensor_id,seq,send_epoch_ns,send_time,size_bytes`. Việc kết nối hai bảng theo khóa `(sensor_id,seq)` là cơ sở tính tỷ lệ nhận và độ trễ ứng dụng.

## 3. MQTT QoS và phạm vi bảo đảm

**QoS 0 – At most once:** gói PUBLISH không yêu cầu xác nhận MQTT từ broker đối với mỗi thông điệp. Giảm overhead xác nhận nhưng không đảm bảo khôi phục khi bản tin không được chuyển tới nơi nhận.

**QoS 1 – At least once:** phía phát dùng PUBLISH và nhận PUBACK ở chặng MQTT, cho phép phát lại theo cơ chế giao thức; có khả năng một thông điệp được nhận hơn một lần. Việc triển khai phải đếm cả bản tin trùng lặp, không chỉ đếm tổng số dòng trong CSV.

**Ranh giới bảo đảm:** QoS MQTT chỉ áp dụng trên kết nối MQTT, không bảo đảm UDP sensor → gateway. Gateway hiện gọi `client.publish()` và theo dõi mã trạng thái enqueue; mã này **chưa cung cấp chứng cứ xác nhận từng bản tin QoS 1 hoàn tất PUBACK**, nên không được mô tả là đã đảm bảo phát thành công toàn bộ thông điệp đầu cuối. Subscriber yêu cầu subscription QoS 1, trong khi chất lượng phát thực tế bị giới hạn bởi QoS của publisher và điều kiện vận hành.

## 4. Thành phần phần mềm và môi trường thử nghiệm

| Thành phần | File dự án | Vai trò |
|---|---|---|
| Sensor | `sensor.py` | Phát UDP payload 10 byte, ghi log gửi |
| Gateway | `mqtt/gw_mqtt.py` | UDP → MQTT publish QoS 0/1 |
| Broker | `mqtt/mosq.conf` | Cấu hình Mosquitto TCP port 1883 |
| Subscriber | `mqtt/srv_mqtt.py` | Subscribe topic và ghi log nhận |
| Topology | `topology/topo.py` | Mạng LAN–WAN–server trên Mininet |
| K1 runner | `mqtt/run_mqtt_k1.py` | Dựng môi trường và chạy QoS 0/1 |
| K2 runner | `mqtt/run_mqtt_k2.py` | Quét nhiều mức packet loss ở RTT mục tiêu 100 ms |
| Analyzer | `mqtt/analyze_mqtt.py` | Tính số tin hợp lệ, trùng, mất và độ trễ từ CSV |
| Unit tests | `mqtt/tests/` | Kiểm tra logic offline, **không phải dữ liệu Mininet** |

`mqtt/mosq.conf` cho phép truy cập anonymous để đơn giản hóa thí nghiệm trong **mạng lab cô lập**; không triển khai cấu hình này trên mạng công cộng. Các phép đo liên quan TLS thuộc phần đối chứng/phân công với Hoàng Lân và phải báo cáo riêng về overhead và thời gian bắt tay.

## 5. Thiết kế thí nghiệm

### 5.1. K1 – Đường truyền tốt

- Cảm biến mặc định: 20 host, 60 giây, 1 thông điệp/giây/host.
- MQTT: QoS 0 và QoS 1 chạy thành các lượt tách biệt.
- Mạng WAN cấu hình: 10 Mbps, 0% packet loss, **RTT mục tiêu khoảng 20 ms** (mỗi chiều cấu hình 10 ms).
- Cần thu: log sensor, log gateway, log broker/subscriber, `server.csv`, `mqtt.pcap` và `summary.json`.

Các giá trị delay/rate là *cấu hình*, chưa được phép khẳng định là RTT và throughput đo thực tế. Cần chạy ping/đo mạng để xác nhận.

### 5.2. K2 – Tác động của mất gói

- Giữ điều kiện cảm biến và logic ứng dụng có thể so sánh với K1.
- RTT mục tiêu **100 ms** (50 ms cấu hình trên mỗi chiều WAN).
- Packet loss được cấu hình **0%, 5%, 10%, 20% trên từng chiều mạng**.
- Chạy cả QoS 0 và QoS 1, nhiều lượt lặp, lưu từng kết quả riêng biệt.
- Mỗi chiều có thể mất gói độc lập; **không được nhầm loss cấu hình mỗi chiều với xác suất mất toàn đường truyền**.

Thử nghiệm K2 làm rõ cách cơ chế xác nhận MQTT tương tác với mất gói nhưng vẫn phải tách ảnh hưởng TCP, buffering và UDP sensor→gateway. Không thể kết luận QoS 1 luôn đạt tỷ lệ 100% hoặc luôn có latency thấp hơn QoS 0.

### 5.3. Nguyên tắc đối chứng HTTP/CoAP

Các giao thức phải dùng cùng payload dữ liệu ứng dụng, số lượng cảm biến, chu kỳ phát, topology và điều kiện mạng. Phải báo cáo rõ những chặng truyền khác nhau và cách tính overhead. Chỉ so sánh các chỉ tiêu cùng định nghĩa (ví dụ delivery end-to-end chứ không so sánh trực tiếp số gói TCP với số bản tin cảm biến).

## 6. Các chỉ số đánh giá và cách tính

Gọi `S` là tập khóa `(sensor_id,seq)` đã gửi theo log sensor; `R` là tập khóa nhận được theo log subscriber; `N_R` là số dòng nhận kể cả trùng:

**Tỷ lệ nhận end-to-end**
```text
delivery_ratio = |S ∩ R| / |S|
```

**Số bản tin thiếu**
```text
missing_count = |S - R|
```

**Số bản tin trùng**
```text
duplicate_rows = số dòng nhận - số khóa nhận duy nhất
```

**Độ trễ ứng dụng theo từng khóa nhận**
```text
delay_ms = (recv_epoch_ns - send_epoch_ns) / 1,000,000
```

Chỉ lấy lần nhận đầu tiên nếu có bản tin trùng. Tính mean, median, P95 theo **danh sách thông điệp nhận khớp**. Các phép đo `send_epoch_ns` và `recv_epoch_ns` trong cùng một VM có thể so sánh trên đồng hồ hệ điều hành đó; nếu chuyển sang nhiều máy vật lý cần phương pháp đồng bộ clock.

**Overhead trên dây:** dùng PCAP xác định số frame/byte và cách tính rõ ràng (IP, TCP, MQTT headers, retransmission và ACK). Không được so sánh số byte của payload 10 byte với kích thước toàn frame rồi kết luận chỉ có overhead MQTT; phải phân tách các lớp.

**Độ tin cậy thống kê:** lặp mỗi cấu hình nhiều lần, tổng hợp mean và độ phân tán; không công bố CI hoặc nhận xét có ý nghĩa thống kê nếu không có đủ số mẫu.

## 7. Kết quả thực nghiệm – biểu mẫu cần điền số thực

### Bảng 1. K1 (để trống đến khi chạy thật)

| QoS | Số lượt | Tổng tin gửi | Tỷ lệ nhận (%) | Delay trung bình (ms) | P95 (ms) | Overhead (byte/message) |
|---|---:|---:|---:|---:|---:|---:|
| 0 | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ PCAP* |
| 1 | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ dữ liệu* | *Chờ PCAP* |

### Bảng 2. K2 (để trống đến khi chạy thật)

| Loss cấu hình mỗi chiều (%) | QoS | Lượt chạy | Delivery (%) | Mean delay (ms) | P95 (ms) | Bản tin trùng |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 / 1 | *Chờ* | *Chờ* | *Chờ* | *Chờ* | *Chờ* |
| 5 | 0 / 1 | *Chờ* | *Chờ* | *Chờ* | *Chờ* | *Chờ* |
| 10 | 0 / 1 | *Chờ* | *Chờ* | *Chờ* | *Chờ* | *Chờ* |
| 20 | 0 / 1 | *Chờ* | *Chờ* | *Chờ* | *Chờ* | *Chờ* |

**Tình trạng bằng chứng lúc lập bản nháp:** GitHub có mã nguồn, công cụ thí nghiệm và ảnh Wireshark QoS 0/1 do nhóm cung cấp nhưng **chưa có đủ CSV/PCAP và metadata thí nghiệm K1/K2 đáng kiểm chứng**. Vì vậy không thể viết “QoS 1 cải thiện x%” hay “K1 đạt y ms” khi chưa có số đo.

## 8. Thảo luận kỳ vọng và giới hạn

Về nguyên lý, cơ chế QoS 1 bổ sung trao đổi xác nhận và khả năng truyền lại nên có thể đổi overhead/latency để tăng mức đảm bảo trên chặng MQTT; hiệu quả end-to-end phụ thuộc điều kiện mạng, TCP và chặng UDP upstream. Đây là **giả thuyết cần thử**, không phải kết luận thực nghiệm.

Mininet mô phỏng topology, băng thông, delay và loss, **không đại diện mặc định cho CPU/RAM hoặc năng lượng tiêu thụ của các thiết bị IoT thật**. Muốn kết luận về tài nguyên edge cần thêm phép đo giới hạn hoặc hệ thống phần cứng phù hợp. Bộ công cụ hiện chỉ mô tả Paho MQTT, Mosquitto và đo đạc trên máy ảo Linux; không chứng minh hành vi trên vi điều khiển thực tế.

Các hạn chế khác:
- Không có số liệu thực nghiệm được lưu trong repo tại thời điểm lập bản thảo.
- K2 hiện đặt loss trên **hai chiều** riêng biệt; cần thống nhất với các nhóm HTTP/CoAP.
- Cần xác minh PUBLISH/PUBACK trong PCAP QoS1; tên ảnh chụp alone không đủ.
- Chưa có bảng chứng minh TLS/DTLS overhead đáng tin cậy.
- Mục tiêu RTT phải được đo đối chứng.

## 9. Kết luận phần MQTT (bản nháp)

Nhóm đã xây dựng các thành phần phần mềm cho tuyến UDP Sensor → MQTT Gateway → Mosquitto Broker → MQTT Subscriber, hỗ trợ QoS 0/1 và có công cụ tổ chức thí nghiệm K1/K2. Bộ khung đo cho phép tính các chỉ số end-to-end dựa trên `sensor_id`, `seq` và timestamp.

Phần kết luận **so sánh hiệu năng** chỉ được viết sau khi có thực nghiệm tái lập, PCAP, bảng số liệu đo và đối chứng cùng HTTP/CoAP. Hiện không đủ bằng chứng để kết luận MQTT hoặc QoS nào tốt nhất cho mọi điều kiện mạng.

## 10. Dấu vết nguồn trong repository

- `sensor.py`
- `mqtt/gw_mqtt.py`, `mqtt/srv_mqtt.py`, `mqtt/mosq.conf`
- `mqtt/run_mqtt_k1.py`, `mqtt/run_mqtt_k2.py`, `mqtt/analyze_mqtt.py`
- `mqtt/README.md`, `mqtt/RUNBOOK_A3_A5.md`, `mqtt/A7_DATA_INVENTORY_2026-12-03.md`
- `topology/topo.py`
- `http/run_one.py`, `http/analyze.py`

**Bản thảo này đáp ứng đầu ra A8: có phần nội dung MQTT để ghép báo cáo nháp, đồng thời giữ chỗ rõ ràng cho các kết quả chưa được đo.**
