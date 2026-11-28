"""/api/redovisning/{ar} + exports + /api/bokslut."""
import csv
import io
import json
import sqlite3
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from . import db, domain
from .r_kalkyl import _assumptions

router = APIRouter(prefix="/api", tags=["redovisning"])


def _doc(ar):
    conn = db.get_conn()
    ant = _assumptions(conn)
    return domain.redovisning(
        ar, db.rows(conn, "SELECT * FROM transactions"),
        db.rows(conn, "SELECT * FROM bokslut"),
        db.rows(conn, "SELECT * FROM units"), ant["ovriga"])


def _check_year(ar):
    if not (1900 <= ar <= 2999):
        raise HTTPException(404, "okar")


@router.get("/redovisning/{ar}")
def get_redovisning(ar: int):
    _check_year(ar)
    return _doc(ar)


def _attachment(body, ctype, name):
    return Response(content=body, media_type=ctype,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/redovisning/{ar}/export.json")
def export_json(ar: int):
    _check_year(ar)
    return _attachment(json.dumps(_doc(ar), ensure_ascii=False), "application/json",
                       f"redovisning-{ar}.json")


@router.get("/redovisning/{ar}/export.csv")
def export_csv(ar: int):
    _check_year(ar)
    doc = _doc(ar)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["del", "rad", "belopp"])
    for rad in doc["resultatrakning"]:
        w.writerow(["resultatrakning", rad["rad"], rad["belopp"]])
    for rad in doc["balansrakning"]:
        w.writerow(["balansrakning", rad["rad"], rad["belopp"]])
    return _attachment(buf.getvalue(), "text/csv", f"redovisning-{ar}.csv")


class BokslutIn(BaseModel):
    ar: int
    summa_tillgangar: float
    summa_skulder: float
    resultat: float
    ovriga_nyckeltal_json: str = "{}"


@router.post("/bokslut", status_code=201)
def create_bokslut(body: BokslutIn):
    conn = db.get_conn()
    try:
        cur = conn.execute("INSERT INTO bokslut (ar, summa_tillgangar, summa_skulder, resultat, "
                           "ovriga_nyckeltal_json) VALUES (?,?,?,?,?)",
                           tuple(body.model_dump().values()))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(409, f"bokslut for {body.ar} finns redan")
    return db.rows(conn, "SELECT * FROM bokslut WHERE id=?", (cur.lastrowid,))[0]


@router.get("/bokslut")
def list_bokslut():
    return {"items": db.rows(db.get_conn(), "SELECT * FROM bokslut ORDER BY ar")}
