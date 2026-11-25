import logging
from datetime import datetime, timezone
from email.utils import format_datetime
from functools import wraps

from flask import jsonify, make_response, request

log = logging.getLogger("sunset")


def http_date(dt):
    # HTTP-date theo RFC 7231, ví dụ: Thu, 31 Dec 2026 23:59:59 GMT
    return format_datetime(dt, usegmt=True)


def deprecate_at(sunset_date, replacement=None):
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **kw):
            now = datetime.now(timezone.utc)

            # Sau sunset: không gọi hàm gốc, trả 410 Gone
            if now >= sunset_date:
                return jsonify({"error": "gone",
                                "sunset": http_date(sunset_date),
                                "use_instead": replacement}), 410

            # Trước sunset: chạy bình thường rồi gắn header
            result = fn(*a, **kw)
            body, status = result if isinstance(result, tuple) else (result, 200)
            r = make_response(jsonify(body), status)
            r.headers["Sunset"] = http_date(sunset_date)
            r.headers["Deprecation"] = "true"
            if replacement:
                r.headers["Link"] = f'<{replacement}>; rel="successor-version"'

            log.warning("deprecated_call %s %s", request.path, request.remote_addr)
            return r
        return inner
    return wrap