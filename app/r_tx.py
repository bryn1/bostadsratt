"""/api/transactions CRUD, filters and monthly bulk-avgift booking."""
import datetime as _dt
import re
import sqlite3
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from typing import Literal
from . import db

router = APIRouter(prefix="/api/transactions", tags=["transactions"])

KAT = Literal["avgift", "ovriga_intakter", "skatt_fastighet", "ranta", "drift_el_vatten",
               "stad", "sophamtning", "forvaltning", "underhall", "planerat_underhall", "ovrigt"]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MANAD_YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def manad_like(manad: str) -> str:
    """N1: GET /api/transactions `manad` accepts BOTH 'YYYY-MM' AND a bare month number
    1–12 (the UI filter sends integers). Returns a datum LIKE pattern; bare numbers match
    the month in EVERY year (combine with ?ar= to pin the year). Anything else -> 422,
    never a silently-empty result."""
    m = manad.strip()
    if _MANAD_YM_RE.match(m):
        return f"{m}-%"
    if m.isdigit() and 1 <= int(m) <= 12:
        return f"____-{int(m):02d}-%"  # 4 understrekar = ISO-året; matchar alla år
    raise HTTPException(422, "manad måste vara YYYY-MM eller ett månadsnummer 1–12")


def is_valid_iso_date(s: str) -> bool:
    """Strict ISO YYYY-MM-DD: correct shape AND a real calendar date (2024-13-45 -> False)."""
    if not s or not _DATE_RE.match(s):
        return False
    try:
        _dt.date.fromisoformat(s)
        return True
    except ValueError:
        return False


class TxIn(BaseModel):
    datum: str
    belopp: float = Field(gt=0)
    riktning: Literal["inflow", "outflow"]
    kategori: KAT
    beskrivning: str | None = None
    unit_id: int | None = None
    referens: str | None = None

    @field_validator("datum")
    @classmethod
    def _datum_must_be_iso(cls, v: str) -> str:
        if not is_valid_iso_date(v):
            raise ValueError("datum måste vara ett giltigt ISO-datum (YYYY-MM-DD)")
        return v


class BulkIn(BaseModel):
    manad: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    pris_per_m2: float = Field(gt=0)


@router.get("")
def list_tx(ar: int | None = None, manad: str | None = None, enhet: int | None = None,
            rikting: str | None = None, kategori: str | None = None):
    sql, p = "SELECT * FROM transactions WHERE 1=1", []
    if ar is not None:
        sql += " AND datum LIKE ?"; p.append(f"{ar}-%")
    if manad:
        sql += " AND datum LIKE ?"; p.append(manad_like(manad))
    if enhet is not None:
        sql += " AND unit_id=?"; p.append(enhet)
    if rikting:
        sql += " AND riktning=?"; p.append(rikting)
    if kategori:
        sql += " AND kategori=?"; p.append(kategori)
    items = db.rows(db.get_conn(), sql + " ORDER BY datum, id", p)
    return {"items": items,
            "sum_inflow": sum(t["belopp"] for t in items if t["riktning"] == "inflow"),
            "sum_outflow": sum(t["belopp"] for t in items if t["riktning"] == "outflow")}


@router.post("", status_code=201)
def create_tx(body: TxIn):
    conn = db.get_conn()
    _check_unit(conn, body.unit_id)
    try:
        cur = conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, "
                           "beskrivning, unit_id, referens) VALUES (?,?,?,?,?,?,?)",
                           tuple(body.model_dump().values()))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(400, "felaktig kategori, riktning eller enhets-id")
    return db.rows(conn, "SELECT * FROM transactions WHERE id=?", (cur.lastrowid,))[0]


def _check_unit(conn, unit_id):
    if unit_id is not None and not db.rows(conn, "SELECT id FROM units WHERE id=?", (unit_id,)):
        raise HTTPException(400, "enhets-id finns inte")


def _get(conn, tid):
    r = db.rows(conn, "SELECT * FROM transactions WHERE id=?", (tid,))
    if not r:
        raise HTTPException(404, "transaktion finns inte")
    return r[0]


@router.put("/{tid}")
def update_tx(tid: int, body: TxIn):
    conn = db.get_conn()
    _get(conn, tid)
    _check_unit(conn, body.unit_id)
    try:
        conn.execute("UPDATE transactions SET datum=?, belopp=?, riktning=?, kategori=?, "
                     "beskrivning=?, unit_id=?, referens=? WHERE id=?",
                     (*body.model_dump().values(), tid))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(400, "felaktig kategori, riktning eller enhets-id")
    return db.rows(conn, "SELECT * FROM transactions WHERE id=?", (tid,))[0]


@router.delete("/{tid}", status_code=204)
def delete_tx(tid: int):
    conn = db.get_conn()
    _get(conn, tid)
    conn.execute("DELETE FROM transactions WHERE id=?", (tid,))
    conn.commit()


@router.post("/bulk-avgift", status_code=201)
def bulk_avgift(body: BulkIn):
    """One avgift tx per unit: belopp = areal_m2 * pris_per_m2, beskrivning 'Avgift YYYY-MM'."""
    conn = db.get_conn()
    dup = conn.execute("SELECT COUNT(*) c FROM transactions WHERE kategori='avgift' "
                       "AND datum LIKE ?", (f"{body.manad}-%",)).fetchone()["c"]
    if dup:
        raise HTTPException(409, f"avgift för {body.manad} är redan bokfört")
    n = 0
    for u in db.rows(conn, "SELECT id, areal_m2 FROM units"):
        conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning, "
                     "unit_id, referens) VALUES (?,?,?,?,?,?,?)",
                     (f"{body.manad}-01", round(u["areal_m2"] * body.pris_per_m2, 2), "inflow",
                      "avgift", f"Avgift {body.manad}", u["id"], f"AVG-{body.manad}"))
        n += 1
    conn.commit()
    return {"created": n}
