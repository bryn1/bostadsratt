"""/api/kalkyl GET — pure domain calculation over current DB state."""
import json
from fastapi import APIRouter
from . import db, domain

router = APIRouter(prefix="/api/kalkyl", tags=["kalkyl"])


@router.get("")
def get_kalkyl():
    conn = db.get_conn()
    return domain.kalkyl(
        db.rows(conn, "SELECT * FROM transactions"),
        db.rows(conn, "SELECT * FROM units"),
        db.rows(conn, "SELECT * FROM bokslut"),
        _assumptions(conn))


def _assumptions(conn):
    a = db.rows(conn, "SELECT * FROM assumptions WHERE id=1")[0]
    return {**a, "ovriga": json.loads(a.pop("ovriga_json"))}
