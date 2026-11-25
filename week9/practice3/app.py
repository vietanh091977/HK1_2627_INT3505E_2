import logging
from datetime import datetime, timezone, timedelta

from flask import Flask

from sunset import deprecate_at

logging.basicConfig(level=logging.INFO)   # để thấy log WARNING trong terminal
app = Flask(__name__)

V1_SUNSET = datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

PAST_SUNSET = datetime.now(timezone.utc) - timedelta(days=1)


@app.route("/api/v1/old/<int:uid>")
@deprecate_at(PAST_SUNSET, replacement="/api/v2/users")
def get_old(uid):
    return {"id": uid}


@app.route("/api/v1/users/<int:uid>")
@deprecate_at(V1_SUNSET, replacement="/api/v2/users")
def get_v1(uid):
    return {"id": uid, "full_name": "Nguyễn Văn A"}


if __name__ == "__main__":
    app.run(debug=True)