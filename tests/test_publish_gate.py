"""Publish-läge gates (MC 12962): under PUBLISH_MODE=1 production is structurally unable
to carry demo data. Two mechanisms are gated, both reading env per call (door.py
door_token() idiom): POST /api/seed/reset answers 403, and get_conn's auto-seed of an
empty db is skipped (a fresh db stays EMPTY; explicit seed()/reset() in dev/test unchanged).

Isolated DB per the file-local BOSTADSRATT_DB pattern via monkeypatch; the repo db and
:8651 are never touched. Env is flipped per test with monkeypatch, the gate client is
created after the flip (test_door.py posture).
"""
import os
import pathlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)

from app import db  # noqa: E402  (_init_done cache hygiene, test_demo_guard.py idiom)
from app.main import app  # noqa: E402


def _fresh_db(monkeypatch, name):
    """Scratch db file + env pointer, fresh-process posture (app/db.py _init_done cache)."""
    db_file = _ROOT / ".tmp" / name
    if db_file.exists():  # fresh per run: rows must not persist across runs
        db_file.unlink()
    monkeypatch.setenv("BOSTADSRATT_DB", str(db_file))
    db._init_done.discard(str(db_file))
    return db_file


def _count(db_file, table):
    conn = sqlite3.connect(str(db_file))
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def test_seed_reset_403_under_publish_mode_rows_untouched(monkeypatch):
    db_file = _fresh_db(monkeypatch, "test_publish_gate_seed.db")
    # dev posture: seed via the dev endpoint, then a mutation reset() would revert
    monkeypatch.delenv("PUBLISH_MODE", raising=False)
    dev = TestClient(app)
    assert dev.post("/api/seed/reset").json() == {"ok": True}
    antaganden = {"ranta": 0.99, "buffert_pct": 5.0, "underhall_per_m2_year": 55.0}
    assert dev.put("/api/assumptions", json=antaganden).json()["ranta"] == 0.99
    tx_before = _count(db_file, "transactions")
    # flip to publish posture, client created after the flip
    monkeypatch.setenv("PUBLISH_MODE", "1")
    pub = TestClient(app)
    r = pub.post("/api/seed/reset")
    assert r.status_code == 403
    out = r.json()
    assert out["ok"] is False
    assert "PUBLISH_MODE" in out["fel"]
    # rows untouched: a reset would wipe+reseed and restore ranta 0.035
    assert dev.get("/api/assumptions").json()["ranta"] == 0.99
    assert _count(db_file, "units") == 36
    assert _count(db_file, "transactions") == tx_before
    db._init_done.discard(str(db_file))


def test_get_conn_skips_autoseed_under_publish_mode_same_file_seeds_when_unset(monkeypatch):
    db_file = _fresh_db(monkeypatch, "test_publish_gate_conn.db")
    monkeypatch.setenv("PUBLISH_MODE", "1")
    conn = db.get_conn()  # schema only — the empty-db auto-seed trigger is gated off
    try:
        assert conn.execute("SELECT COUNT(*) c FROM units").fetchone()["c"] == 0
    finally:
        conn.close()
    # same fresh file, publish posture lifted → dev auto-seed still fires (the gate
    # discriminates, it does not blanket-disable seeding)
    monkeypatch.delenv("PUBLISH_MODE")
    db._init_done.discard(str(db_file))
    conn = db.get_conn()
    try:
        assert conn.execute("SELECT COUNT(*) c FROM units").fetchone()["c"] == 36
    finally:
        conn.close()
    db._init_done.discard(str(db_file))
