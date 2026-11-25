import uuid
from datetime import datetime, timezone


def v1_create_order(body):
    """Handler cũ: response đơn giản."""
    return {"order_id": f"v1-{uuid.uuid4().hex[:8]}",
            "account_id": body.get("account_id"),
            "status": "created"}


def v2_create_order(body):
    """Handler mới: schema khác (thêm items, created_at)."""
    return {"id": f"ord_{uuid.uuid4().hex[:8]}",
            "account_id": body.get("account_id"),
            "status": "created",
            "items": body.get("items", []),
            "created_at": datetime.now(timezone.utc).isoformat()}