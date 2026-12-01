import os, jwt
from functools import wraps
from flask import Flask, request, jsonify, g
from flask_talisman import Talisman
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
JWT_SECRET = os.environ["JWT_SECRET"]          # export JWT_SECRET=... trước khi chạy

# Lớp 1: security headers
Talisman(app, force_https=False, content_security_policy={"default-src": "'none'"})

# Lớp 2: rate limit
def client_key():
    a = request.headers.get("Authorization", "")
    if a.startswith("Bearer "):
        try:
            c = jwt.decode(a[7:], JWT_SECRET, algorithms=["HS256"],
                           options={"require": ["sub", "exp"]})
            return "u:" + str(c["sub"])
        except jwt.PyJWTError:
            pass
    return "ip:" + get_remote_address()

limiter = Limiter(client_key, app=app,
                  storage_uri="memory://",      # test local; production dùng redis://
                  headers_enabled=True)

# Lớp 3: JWT
def jwt_required(f):
    @wraps(f)
    def w(*args, **kw):
        a = request.headers.get("Authorization", "")
        if not a.startswith("Bearer "):
            return jsonify(err="missing token"), 401
        try:
            g.user = jwt.decode(a[7:], JWT_SECRET, algorithms=["HS256"],
                                options={"require": ["sub", "exp"]})
        except jwt.PyJWTError:
            return jsonify(err="invalid token"), 401
        return f(*args, **kw)
    return w

# Lớp 4: input validation
@app.post("/items")
@limiter.limit("10/minute")
@jwt_required
def create_item():
    body = request.get_json(silent=True)
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not 1 <= len(name) <= 64:
        return {"err": "invalid name"}, 400
    return {"id": 42, "name": name}, 201

@app.errorhandler(429)
def too_many(e):
    return jsonify(error="too many requests"), 429

if __name__ == "__main__":
    app.run(debug=True)