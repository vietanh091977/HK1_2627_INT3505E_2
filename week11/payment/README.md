# Thiết kế Webhook cho hệ thống thanh toán

## Đề bài

Cổng thanh toán cần thông báo cho merchant khi giao dịch chuyển trạng thái (`paid`, `failed`, `refunded`).

- **a)** Viết payload JSON của sự kiện `payment.paid`: chứa những trường nào?
- **b)** Merchant endpoint sập ở lần gửi đầu. Server sẽ làm gì? Merchant nhận cùng sự kiện hai lần thì sao?
- **c)** Đề xuất header xác thực và cơ chế bỏ qua sự kiện đã xử lý.

**Gợi ý:** mỗi *sự kiện* có một `id` duy nhất (không phải mỗi *lần gửi*). Đây là chìa khóa cho câu b và c.

---

## a) Payload sự kiện `payment.paid`

```json
{
  "id": "evt_01HZX3K9",
  "type": "payment.paid",
  "created_at": "2026-12-08T09:30:00Z",
  "api_version": "2026-12-01",
  "data": {
    "payment_id": "pay_8f2a",
    "order_id": "ord_123",
    "merchant_id": "mer_42",
    "amount": 120000,
    "currency": "VND",
    "status": "paid",
    "paid_at": "2026-12-08T09:29:57Z"
  }
}
```

| Trường | Vai trò |
|---|---|
| `id` | Id của **sự kiện**, giữ nguyên ở mọi lần retry. Dùng để chống xử lý trùng. |
| `type` | Cho receiver biết cần xử lý gì (`payment.paid`, `payment.failed`, `payment.refunded`). |
| `created_at` | Phát hiện sự kiện đến **sai thứ tự** hoặc đến trễ so với trạng thái hiện tại. |
| `api_version` | Cho phép đổi cấu trúc payload sau này mà vẫn tương thích. |
| `data` | Dữ liệu nghiệp vụ: id thanh toán, đơn hàng, số tiền, đơn vị tiền, trạng thái. |

Lưu ý: không đưa dữ liệu nhạy cảm (số thẻ...) vào payload. Có thể chỉ gửi id rồi để merchant gọi `GET /payments/{id}` lấy chi tiết.

---

## b) Merchant sập ở lần gửi đầu và nhận trùng sự kiện

### Phía server (sender)

1. Coi lần gửi là **thất bại** nếu timeout, lỗi mạng hoặc status khác 2xx (ví dụ 500, 503).
2. **Retry với exponential backoff + jitter** (ví dụ 1s, 2s, 4s, 8s... cộng thêm độ lệch ngẫu nhiên). Tôn trọng `Retry-After` nếu có.
3. **Giới hạn** số lần thử và tổng thời gian (ví dụ 5 lần trong 24 giờ). Hết lượt thì đánh dấu `failed`, cho merchant xem lịch sử gửi và gửi lại thủ công. Nếu không có cơ chế này, sự kiện vẫn có thể bị mất.
4. Mọi lần retry dùng **cùng `event id`**; chỉ khác số lần thử hoặc `delivery id`.

Kết quả là kiểu giao **at-least-once**: không mặc định giao đúng một lần, nên merchant có thể nhận cùng sự kiện nhiều lần.

### Phía merchant (receiver) khi nhận trùng

- Nếu mỗi lần nhận đều cộng tiền vào doanh thu thì doanh thu bị **tính đôi**.
- Cách đúng:
  - Lưu `event.id` đã xử lý. Gặp lại thì **trả 200 và bỏ qua**, không chạy lại nghiệp vụ.
  - Đặt ràng buộc `UNIQUE(event_id)` và ghi event cùng transaction với nghiệp vụ để tránh race condition khi hai request đến cùng lúc.
  - Xử lý **sai thứ tự** bằng cách so `created_at` (hoặc gọi lại API kiểm tra trạng thái hiện tại) trước khi ghi đè.
  - Trả 2xx **nhanh**, việc nặng xử lý bất đồng bộ.

---

## c) Header xác thực và cơ chế bỏ qua sự kiện đã xử lý

### Header đề xuất

```http
POST /webhooks/payments HTTP/1.1
Content-Type: application/json
X-Webhook-Id: evt_01HZX3K9
X-Webhook-Timestamp: 1765186200
X-Webhook-Signature: v1=5257a869e7ec...
```

- **Chữ ký:** `HMAC_SHA256(secret, timestamp + "." + raw_body)`. Secret được chia sẻ riêng cho từng merchant lúc đăng ký webhook.
- **Receiver kiểm tra:**
  1. Tính lại HMAC trên **raw body** (không phải JSON đã parse), so sánh bằng hàm so sánh hằng thời gian (`hmac.compare_digest`).
  2. Từ chối nếu timestamp lệch quá khoảng 5 phút, để chống **replay attack**.
  3. Tra `X-Webhook-Id` trong bảng `processed_events`; đã có thì bỏ qua.
- Bắt buộc dùng HTTPS cho endpoint.

### Cơ chế bỏ qua sự kiện đã xử lý

```sql
CREATE TABLE processed_events (
  event_id     TEXT PRIMARY KEY,   -- UNIQUE: chống trùng
  processed_at TIMESTAMP NOT NULL DEFAULT now()
);
```

Luồng xử lý:

```
nhận request
  -> xác thực chữ ký + timestamp      (sai: 401/400)
  -> event_id đã có trong bảng?       (có: trả 200, bỏ qua)
  -> BEGIN
       INSERT processed_events(event_id)
       xử lý nghiệp vụ
     COMMIT
  -> trả 200
```

---

## Demo

Kịch bản: lần đầu receiver trả 500, sender retry, receiver nhận lại cùng event ID và chỉ xử lý nghiệp vụ một lần.

### Cài đặt

```bash
pip install flask requests
```

### Chạy

```bash
# Terminal 1
python receiver.py

# Terminal 2
python sender.py
```

Kết quả mong đợi:

```
Lần 1: 500 {"error":"temporary"}
  -> thử lại sau 1.x s
Lần 2: 200 {"status":"ok"}                       # xử lý nghiệp vụ một lần
--- Gửi lại cùng event id (mô phỏng nhận trùng) ---
Lần 1: 200 {"status":"duplicate, ignored"}       # bỏ qua, không xử lý lại
```
