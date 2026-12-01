from app import app

def test_healthz():
    r = app.test_client().get("/healthz")
    assert r.status_code == 200