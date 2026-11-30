"""Cache-Control: no-store på /api-svar (MC 12963) — stale HTTP-cache-kopia av /api/bokslut.

Isolated DB per the file-local BOSTADSRATT_DB pattern (test_api.py idiom); :8651 and the
repo db are never touched.
"""
import os
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)
_TEST_DB = _ROOT / ".tmp" / "test_cache_headers.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["BOSTADSRATT_DB"] = str(_TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_api_response_is_no_store():
    r = client.get("/api/kalkyl")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"


def test_static_asset_not_marked_no_store():
    r = client.get("/index.html")
    assert r.status_code == 200
    assert "no-store" not in r.headers.get("cache-control", "")
