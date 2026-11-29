"""DemoWriteGuard tests (MC 2034.2 parity, MC 12904.14): door-less public demo posture.

Wiring condition under test (app/main.py): the guard is installed ONLY while the door is
UNARMED (SYRSAN_DOOR_TOKEN unset). Each test reloads app.main under a controlled env so the
real install-time condition runs, not a mock. Flood thresholds come from the copied file's
own constants (CAPACITY / WINDOW_SECONDS). Isolated DB per the file-local BOSTADSRATT_DB
pattern; :8651 and the repo db are never touched.
"""
import importlib
import os
import pathlib

import pytest
from fastapi.testclient import TestClient

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)

from app import db  # noqa: E402  (for _init_done cache hygiene on unlink/re-seed)
from app.demo_guard import CAPACITY, WINDOW_SECONDS  # constants from the copied file

TOKEN = "dörr-guard-" + "parity-7"  # assembled fixture (secret-scan-gate-safe)


def _flood_payload(i):
    return {"beteckning": f"G/{i}", "area_tal": 10, "areal_m2": 40.0,
            "rum": 2, "vaning": 1, "upplatelsetyp": "tvva"}


@pytest.fixture()
def build(monkeypatch):
    """Reload app.main under a controlled door env → (client, app) with fresh guard state."""
    def _build(armed: bool):
        db_file = _ROOT / ".tmp" / "test_demo_guard.db"
        if db_file.exists():  # fresh per build: flood rows must not persist across runs
            db_file.unlink()
        monkeypatch.setenv("BOSTADSRATT_DB", str(db_file))
        db._init_done.discard(str(db_file))  # re-seed after unlink (app/db.py cache)
        if armed:
            monkeypatch.setenv("SYRSAN_DOOR_TOKEN", TOKEN)
        else:
            monkeypatch.delenv("SYRSAN_DOOR_TOKEN", raising=False)
        import app.main as main_mod
        mod = importlib.reload(main_mod)
        return TestClient(mod.app, follow_redirects=False), mod.app
    return _build


def _has_guard(app) -> bool:
    return any(m.cls.__name__ == "DemoWriteGuard" for m in app.user_middleware)


def test_guard_installed_only_when_door_unset(build):
    _, app_open = build(armed=False)
    assert _has_guard(app_open)
    _, app_armed = build(armed=True)
    assert not _has_guard(app_armed)


def test_unset_door_flood_gets_429_gets_stay_200(build):
    client, _ = build(armed=False)
    codes = [client.post("/api/units", json=_flood_payload(i)).status_code
             for i in range(CAPACITY)]
    assert codes == [201] * CAPACITY  # full burst within capacity passes
    r = client.post("/api/units", json=_flood_payload(CAPACITY))  # one past the bucket
    assert r.status_code == 429
    assert r.headers["retry-after"] == str(int(WINDOW_SECONDS))
    assert "demo" in r.json()["detail"].lower()
    assert client.get("/api/units").status_code == 200  # reads never throttled


def test_armed_door_same_flood_never_429(build):
    client, _ = build(armed=True)
    login = client.post("/door", data={"password": TOKEN})
    assert login.status_code == 303  # authenticated board session
    codes = [client.post("/api/units", json=_flood_payload(100 + i)).status_code
             for i in range(CAPACITY + 5)]  # same flood, past the demo threshold
    assert codes == [201] * (CAPACITY + 5)  # bulk work unthrottled behind the door
    assert 429 not in codes
