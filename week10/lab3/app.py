from flask import Flask, jsonify
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
metrics = PrometheusMetrics(app)     # tự có /metrics

@app.post("/orders")
def create_order():
    return jsonify({"id": 42}), 201

@app.get("/health")
def health():
    return "ok"

@app.get("/error")                    # endpoint cố tình 500 để có số liệu Error
def error():
    return "boom", 500

if __name__ == "__main__":
    app.run(debug=True)