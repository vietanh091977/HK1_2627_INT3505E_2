# Phân tích Stripe API theo các API Design Patterns

## 1. Giới thiệu

**Stripe** là nền tảng thanh toán trực tuyến. API của Stripe là REST API tại `https://api.stripe.com`, xác thực bằng API key, có chế độ test (sandbox) miễn phí nên rất dễ thử nghiệm. Hiện có hai nhánh: **API v1** (`/v1/...`, phổ biến nhất) và **API v2** (`/v2/...`, mới hơn). Bài này phân tích chủ yếu nhánh v1.

Lý do chọn Stripe: API này công khai tài liệu rất chi tiết và dùng gần như đủ các họ pattern trong bài (CRUD, phân trang, quan hệ, bất đồng bộ qua webhook, idempotency, retry).

---

## 2. Bảng tổng hợp pattern Stripe đang dùng

| # | Pattern | Stripe áp dụng thế nào | Ví dụ endpoint / tham số |
|---|---|---|---|
| 1 | Standard methods | Mỗi tài nguyên có Create, Retrieve, Update, List, và Delete (nếu phù hợp) | `GET /v1/payment_intents/:id`, `GET /v1/payment_intents` |
| 2 | Custom methods | Hành động nghiệp vụ không phải CRUD đặt thành POST có tên hành động | `POST /v1/payment_intents/:id/confirm`, `/capture`, `/cancel` |
| 3 | Cursor pagination | List dùng con trỏ là ID của đối tượng | `limit`, `starting_after`, `ending_before`, trả về `has_more` |
| 4 | Filtering + pagination | Lọc bằng query params, kết hợp phân trang | `GET /v1/payment_intents?customer=cus_...&limit=3` |
| 5 | Cross references / embed có chọn lọc | Mặc định trả về ID của đối tượng liên quan, muốn đầy đủ thì `expand` | `?expand[]=customer` |
| 6 | Idempotency key | Header `Idempotency-Key` cho `POST` | `Idempotency-Key: KG5LxwFBepaKHyUD` |
| 7 | Webhook | Gửi sự kiện đến endpoint đã đăng ký, có chữ ký và retry | Header `Stripe-Signature` |
| 8 | Retry + backoff | Phía Stripe retry webhook với backoff; phía client có rate limit trả 429 | 429 khi vượt giới hạn |
| 9 | Versioning | Phiên bản theo ngày, chọn bằng header | `Stripe-Version` |

---

## 3. Phân tích chi tiết từng pattern

### 3.1 Standard methods

Stripe dùng một bộ phương thức nhất quán cho hầu hết tài nguyên. Ví dụ với PaymentIntent:

```
POST /v1/payment_intents        # tạo
GET  /v1/payment_intents/:id    # đọc một
GET  /v1/payment_intents        # liệt kê
POST /v1/payment_intents/:id    # cập nhật
```

Điểm tốt: client chỉ cần học một cách đặt tên tài nguyên và một cấu trúc phản hồi.

### 3.2 Custom methods

Các hành động không phải đọc/ghi thuần túy được tách thành endpoint riêng, gắn với tài nguyên:

```
POST /v1/payment_intents/:id/confirm
POST /v1/payment_intents/:id/capture
POST /v1/payment_intents/:id/cancel
```

Điểm tốt: tên hành động rõ nghĩa và gắn với tài nguyên. Stripe dùng dấu `/` thay vì dấu `:` mà Geewax đề xuất, nhưng ý tưởng giống nhau.

Hành động còn gắn với **trạng thái**: ví dụ tài liệu cho biết chỉ hủy được PaymentIntent khi nó ở một số trạng thái nhất định (như `requires_payment_method`, `requires_capture`...), nếu không sẽ trả lỗi.

### 3.3 Cursor pagination

```bash
curl -G https://api.stripe.com/v1/customers \
  -u "sk_test_...:" \
  -d limit=3 \
  -d starting_after=cus_4QFJOjw2pOmAGJ
```

Phản hồi có dạng:

```json
{
  "object": "list",
  "url": "/v1/customers",
  "has_more": true,
  "data": [ ... ]
}
```

- `limit` mặc định 10, tối đa 100.
- `starting_after` và `ending_before` nhận ID của một đối tượng và **loại trừ lẫn nhau**.
- Kết quả theo thứ tự thời gian đảo ngược (mới nhất trước).
- Có sẵn helper auto-pagination trong thư viện client, chạy đến khi `has_more` bằng `false`.

### 3.4 Filtering kết hợp phân trang

Danh sách có thể lọc bằng query params (ví dụ theo `customer`), rồi phân trang tiếp:

```
GET /v1/payment_intents?customer=cus_123&limit=3
```

### 3.5 Cross references: ID mặc định, `expand` khi cần

Các đối tượng liên kết với nhau bằng ID (Checkout Session trỏ tới Customer bằng ID của Customer). Mặc định chỉ trả ID. Khi cần đầy đủ, client yêu cầu nhúng:

```bash
curl -G https://api.stripe.com/v1/checkout/sessions/cs_test_xxx \
  -u "sk_test_...:" \
  -d "expand[]"=customer \
  -d "expand[]"=payment_intent
```

Có thể mở rộng nhiều cấp, ví dụ `expand[]=payment_intent.payment_method`, và với danh sách thì dùng `data.` (ví dụ `data.payment_method`).

### 3.6 Idempotency key

```bash
curl https://api.stripe.com/v1/customers \
  -u "sk_test_...:" \
  -H "Idempotency-Key: KG5LxwFBepaKHyUD" \
  -d description="Customer for homework"
```

Theo tài liệu (API v1):

- Client tự sinh key duy nhất (gợi ý UUID v4, dài tối đa 255 ký tự).
- Mọi request `POST` đều nhận idempotency key. `GET` và `DELETE` không cần vì vốn idempotent.
- Stripe lưu status code và body của lần gọi đầu, lần sau cùng key sẽ trả lại đúng kết quả đó.
- Nếu cùng key nhưng tham số khác lần đầu thì báo lỗi, tránh dùng sai.
- Key có thể bị xóa sau ít nhất 24 giờ.

### 3.7 Webhook

Stripe gửi sự kiện (`payment_intent.succeeded`...) đến endpoint merchant đăng ký, thay vì để client liên tục poll.

- **Chữ ký:** header `Stripe-Signature` chứa timestamp `t=` và chữ ký `v1=` (HMAC-SHA256). Phía nhận cần xác thực trên **raw body**; nếu framework parse hoặc đổi body trước thì xác thực sẽ lỗi.
- **Retry:** nếu endpoint không phản hồi thành công, Stripe tự retry; ở live mode theo exponential backoff tối đa khoảng 3 ngày, ở sandbox thì ít lần hơn.
- **Chống trùng:** tài liệu hướng dẫn xác thực chữ ký trước, sau đó kiểm tra đã xử lý sự kiện chưa; nếu rồi thì bỏ qua và trả `200` để dừng retry.
- **Bù sự kiện bị lỡ:** có API List Events để lấy lại sự kiện khi endpoint từng ngừng hoạt động.

### 3.8 Retry, rate limit và backoff

- Khi vượt giới hạn, Stripe trả **HTTP 429** (từ phiên bản `2015-09-08` đã đổi từ 400 sang 429 cho đúng chuẩn).
- Giới hạn mặc định của endpoint là 25 request/giây, một số tài nguyên có giới hạn riêng (ví dụ Search API 20 lần đọc/giây; PaymentIntent tối đa 1000 lần cập nhật mỗi giờ trên mỗi PaymentIntent).
- Tài liệu cũng lưu ý một số 429 không do rate limiter (ví dụ lock timeout).

### 3.9 Versioning

Stripe dùng phiên bản theo ngày, chọn bằng header `Stripe-Version`; mỗi tài khoản có một phiên bản mặc định được ghim. Webhook endpoint cũng có phiên bản API riêng cần nâng cấp khi đổi phiên bản. Cách này giúp thay đổi gây lỗi tương thích không đến bất ngờ với client cũ.

---

## 4. Anti-pattern

Stripe là API được đánh giá cao, nên các điểm dưới đây nên hiểu là **điểm lệch so với khuyến nghị của giáo trình hoặc đánh đổi có chủ đích**, không phải lỗi thiết kế hiển nhiên. Mỗi mục đều nêu bằng chứng và đề xuất sửa.

### 4.1 Cập nhật một phần bằng `POST` thay vì `PATCH`

**Hiện trạng:** cập nhật tài nguyên dùng `POST` vào đường dẫn của chính tài nguyên:

```
POST /v1/customers/:id        # cập nhật customer
POST /v1/payment_intents/:id  # cập nhật PaymentIntent
```

Ví dụ trong tài liệu: `curl https://api.stripe.com/v1/customers/{{CUSTOMER_ID}} -d "metadata[order_id]=6735"`, chỉ gửi trường cần đổi.

`POST` không mặc định idempotent. Vì vậy cập nhật bằng `POST` buộc Stripe phải cho `POST` nào cũng nhận `Idempotency-Key` để retry an toàn.

### 4.2 Hai kiểu phân trang khác nhau trong cùng API

**Hiện trạng:**
- List dùng `starting_after`, `ending_before` và trả `has_more`.
- Search dùng `page` và trả `next_page`.
- Namespace `/v2` lại có giao diện phân trang khác với `/v1`.

Cùng một nhu cầu "lấy trang tiếp theo" nhưng client phải học nhiều cách, và code auto-pagination không dùng chung được giữa các endpoint.

**Lý do:** Search dựa trên truy vấn nên khó dùng "đứng sau đối tượng X" như list; còn v2 là thế hệ mới. Đây là cái giá của việc tiến hóa API.

### 4.3 Đánh đổi của idempotency: retry cùng key có thể trả lại lỗi 5xx đã lưu

**Hiện trạng (v1):** kết quả lần đầu, kể cả lỗi `500`, được lưu và trả lại cho các lần gửi cùng key.

5xx là loại lỗi có thể retry. Nhưng nếu client retry mù với cùng key thì sẽ nhận lại đúng lỗi cũ, không bao giờ thực sự thử lại. Client phải biết phân biệt: lỗi do mạng (chưa có kết quả) thì dùng lại key; lỗi `500` đã được lưu thì cần xử lý khác (tra cứu trạng thái hoặc dùng key mới có chủ đích).

Đây là đánh đổi hợp lý để đảm bảo "không thực hiện trùng", và tài liệu có nói rõ, nhưng nó làm hợp đồng retry khó đoán hơn. Tài liệu cho biết v2 đổi cách làm: retry không lặp lại thao tác đã thành công và Stripe cố hoàn tất công việc lỗi một phần. Điều đó cũng cho thấy hai nhánh API có hành vi idempotency khác nhau.

---

## 5. Kết luận

| Họ pattern | Stripe dùng | Đánh giá nhanh |
|---|---|---|
| CRUD lõi | Standard methods, custom methods | Nhất quán, lệch ở động từ cập nhật |
| Truy vấn | Cursor pagination, filter, search | Tốt, nhưng cursor không thống nhất giữa list và search |
| Quan hệ | Tham chiếu bằng ID, `expand` | Tốt, linh hoạt |
| Bất đồng bộ | Webhook, trạng thái trên tài nguyên | Đúng at-least-once, receiver phải tự chống trùng |
| Bền vững | Idempotency key, 429, versioning | Rất mạnh, đánh đổi cần hiểu kỹ |

Bài học: Stripe không "tránh mọi anti-pattern" mà chọn đánh đổi có chủ đích, chấp nhận trade-off và bù lại bằng tài liệu rõ ràng.

---

## 6. Nguồn

- Stripe API: Idempotent requests, https://docs.stripe.com/api/idempotent_requests
- Stripe API: Pagination, https://docs.stripe.com/api/pagination
- Stripe Docs: How pagination works, https://docs.stripe.com/api-pagination
- Stripe Docs: Expanding responses, https://docs.stripe.com/docs/expand
- Stripe Docs: Rate limits, https://docs.stripe.com/docs/rate-limits
- Stripe Changelog 2015-09-08: rate-limited requests return 429, https://docs.stripe.com/changelog/2015-09-08/rate-limited-requests-return-429-no-rate-limit
- Stripe Docs: Manage webhook endpoints, https://docs.stripe.com/events/manage-webhook-endpoints
- Stripe Docs: Webhook signature, https://docs.stripe.com/webhooks/signature
- Stripe API: Payment Intents (confirm, capture, cancel, update), https://docs.stripe.com/api/payment_intents
- Stripe API: Update a customer, https://docs.stripe.com/api/customers/update
- JJ Geewax, *API Design Patterns* (Manning, 2021)
- James Higginbotham, *Principles of Web API Design* (Addison-Wesley, 2022)