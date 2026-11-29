"""Door-gate tests (BRIEF-doorgate.md, MC 12918): env-gated access door.

Isolated DB per the file-local BOSTADSRATT_DB pattern (test_api.py); env flipped per
test with monkeypatch (the door reads SYRSAN_DOOR_TOKEN per request). One subprocess
test proves server.py's PUBLISH_MODE fail-closed guard on port 8781 + scratch db —
:8651 and the repo db are never touched.
"""
import os
import pathlib
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)
_TEST_DB = _ROOT / ".tmp" / "test_door.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["BOSTADSRATT_DB"] = str(_TEST_DB)

from app.main import app  # noqa: E402
from app.door import COOKIE  # noqa: E402

TOKEN = "dörr-test-" + "fixture-42"  # assembled fixture (MC#939 gate-safe); non-ascii kept (bytes-compare proof)


@pytest.fixture()
def client():
    return TestClient(app, follow_redirects=False)


def _gated(monkeypatch):
    monkeypatch.setenv("SYRSAN_DOOR_TOKEN", TOKEN)


def test_unset_token_serves_open(client, monkeypatch):
    monkeypatch.delenv("SYRSAN_DOOR_TOKEN", raising=False)
    r = client.get("/")
    assert r.status_code == 200


def test_gated_root_401_door_page(client, monkeypatch):
    _gated(monkeypatch)
    r = client.get("/")
    assert r.status_code == 401
    assert "åtkomstkrav" in r.text
    assert "Logga in" in r.text
    assert TOKEN not in r.text  # token never in any response


def test_gated_api_and_export_blocked_without_cookie(client, monkeypatch):
    _gated(monkeypatch)
    assert client.get("/api/units").status_code == 401
    r = client.get("/api/redovisning/2024/export.csv")
    assert r.status_code == 401
    assert "åtkomstkrav" in r.text


def test_wrong_password_rerenders_401(client, monkeypatch):
    _gated(monkeypatch)
    r = client.post("/door", data={"password": "fel-gissning"})
    assert r.status_code == 401
    assert "Felaktigt" in r.text
    assert "fel-gissning" not in r.text  # the guess is never echoed back


def test_correct_password_sets_cookie_and_unlocks(client, monkeypatch):
    _gated(monkeypatch)
    r = client.post("/door", data={"password": TOKEN})
    assert r.status_code == 303
    assert r.headers["location"] == "./"  # relative → works under /syrsan/ prefix
    sc = r.headers["set-cookie"]
    assert f"{COOKIE}=" in sc
    assert "HttpOnly" in sc and "SameSite=lax" in sc and "Path=/" in sc
    assert "Max-Age" not in sc and "Expires" not in sc  # session cookie, no expiry
    assert client.get("/").status_code == 200
    assert client.get("/api/units").status_code == 200


def test_publish_mode_without_token_refuses_to_start(tmp_path):
    env = {**os.environ, "PUBLISH_MODE": "1", "PORT": "8781"}
    env.pop("SYRSAN_DOOR_TOKEN", None)
    env["BOSTADSRATT_DB"] = str(tmp_path / "guard.db")  # scratch db, never the repo one
    r = subprocess.run([sys.executable, str(_ROOT / "app" / "server.py")], env=env,
                       capture_output=True, text=True, timeout=15)
    assert r.returncode != 0
    assert "SYRSAN_DOOR_TOKEN" in r.stderr
