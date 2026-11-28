"""/api/units CRUD."""
import sqlite3
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from . import db

router = APIRouter(prefix="/api/units", tags=["units"])


class UnitIn(BaseModel):
    beteckning: str
    area_tal: int
    areal_m2: float
    rum: int
    vaning: int
    upplatelsetyp: str  # 'etta'|'tvva'|'treva'|'fyra'


@router.get("")
def list_units():
    return {"items": db.rows(db.get_conn(), "SELECT * FROM units ORDER BY id")}


@router.post("", status_code=201)
def create_unit(body: UnitIn):
    conn = db.get_conn()
    try:
        cur = conn.execute("INSERT INTO units (beteckning, area_tal, areal_m2, rum, vaning, "
                           "upplatelsetyp) VALUES (?,?,?,?,?,?)",
                           (body.beteckning, body.area_tal, body.areal_m2, body.rum,
                            body.vaning, body.upplatelsetyp))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(409, f"beteckning {body.beteckning} finns redan")
    return db.rows(conn, "SELECT * FROM units WHERE id=?", (cur.lastrowid,))[0]


def _get(conn, uid):
    r = db.rows(conn, "SELECT * FROM units WHERE id=?", (uid,))
    if not r:
        raise HTTPException(404, "enhet finns inte")
    return r[0]


@router.put("/{uid}")
def update_unit(uid: int, body: UnitIn):
    conn = db.get_conn()
    _get(conn, uid)
    try:
        conn.execute("UPDATE units SET beteckning=?, area_tal=?, areal_m2=?, rum=?, vaning=?, "
                     "upplatelsetyp=? WHERE id=?",
                     (body.beteckning, body.area_tal, body.areal_m2, body.rum, body.vaning,
                      body.upplatelsetyp, uid))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(409, f"beteckning {body.beteckning} finns redan")
    return db.rows(conn, "SELECT * FROM units WHERE id=?", (uid,))[0]


@router.delete("/{uid}", status_code=204)
def delete_unit(uid: int):
    conn = db.get_conn()
    _get(conn, uid)
    ref = conn.execute("SELECT (SELECT COUNT(*) FROM rights WHERE unit_id=?) + "
                       "(SELECT COUNT(*) FROM transactions WHERE unit_id=?) c", (uid, uid)
                       ).fetchone()["c"]
    if ref:
        raise HTTPException(409, "enheten refereras av rättighet eller transaktioner")
    conn.execute("DELETE FROM units WHERE id=?", (uid,))
    conn.commit()
