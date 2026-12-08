import hmac, hashlib, time
from flask import Flask, request, jsonify

app = Flask(__name__)
SECRET = b"whsec_demo"
processed = set()              # thực tế: bảng DB có UNIQUE(event_id)
fail_once = {"done": False}    # mô phỏng lỗi 500 ở lần đầu


@app.post("/webhooks/payments")
def webhook():
    raw = request.get_data()
    ts = request.headers.get("X-Webhook-Timestamp", "0")
    sig = request.headers.get("X-Webhook-Signature", "")

    if abs(time.time() - int(ts)) > 300:
        return jsonify(error="timestamp too old"), 400

    expected = "v1=" + hmac.new(
        SECRET, f"{ts}.".encode() + raw, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return jsonify(error="bad signature"), 401

    event = request.get_json()
    if event["id"] in processed:                      # chống trùng
        print("Bỏ qua sự kiện trùng:", event["id"])
        return jsonify(status="duplicate, ignored"), 200

    if not fail_once["done"]:                         # lần đầu trả 500
        fail_once["done"] = True
        print("Giả lập lỗi 500")
        return jsonify(error="temporary"), 500

    processed.add(event["id"])
    print("Xử lý nghiệp vụ:", event["data"]["payment_id"])
    return jsonify(status="ok"), 200


if __name__ == "__main__":
    app.run(port=5000)