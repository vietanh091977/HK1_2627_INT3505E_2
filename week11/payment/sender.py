import hmac, hashlib, json, random, time
import requests

URL = "http://localhost:5000/webhooks/payments"
SECRET = b"whsec_demo"

event = {
    "id": "evt_01HZX3K9",
    "type": "payment.paid",
    "created_at": "2026-12-08T09:30:00Z",
    "data": {"payment_id": "pay_8f2a", "order_id": "ord_123",
             "amount": 120000, "currency": "VND", "status": "paid"},
}
body = json.dumps(event).encode()


def send_with_retry(max_attempts=5, base=1.0):
    for attempt in range(1, max_attempts + 1):
        ts = str(int(time.time()))
        sig = "v1=" + hmac.new(SECRET, f"{ts}.".encode() + body,
                               hashlib.sha256).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Id": event["id"],        # cùng id ở mọi lần retry
            "X-Webhook-Timestamp": ts,
            "X-Webhook-Signature": sig,
        }
        try:
            r = requests.post(URL, data=body, headers=headers, timeout=5)
            print(f"Lần {attempt}: {r.status_code} {r.text.strip()}")
            if r.status_code < 300:
                return True
            if r.status_code not in (408, 429, 500, 502, 503, 504):
                return False                    # lỗi 4xx khác: không retry mù quáng
        except requests.RequestException as e:
            print(f"Lần {attempt}: lỗi mạng {e}")

        delay = base * 2 ** (attempt - 1)       # 1s, 2s, 4s, 8s...
        delay += random.uniform(0, delay / 2)   # jitter
        print(f"  -> thử lại sau {delay:.1f}s")
        time.sleep(delay)
    return False


if __name__ == "__main__":
    send_with_retry()
    print("--- Gửi lại cùng event id (mô phỏng nhận trùng) ---")
    send_with_retry()