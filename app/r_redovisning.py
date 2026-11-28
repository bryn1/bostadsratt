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
        raise HTTPException(404, "okänt år")


@router.get("/redovisning/{ar}")
def get_redovisning(ar: int):
    _check_year(ar)
    return _doc(ar)


class BerattelseIn(BaseModel):
    text: str


def _resultat_for(conn, ar):
    return round(conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN riktning='inflow' THEN belopp ELSE -belopp END),0) s "
        "FROM transactions WHERE datum LIKE ?", (f"{ar}-%",)).fetchone()["s"], 2)


@router.put("/redovisning/{ar}/berattelse")
def put_berattelse(ar: int, body: BerattelseIn):
    """Store the editable förvaltningsberättelse in bokslut.ovriga_nyckeltal_json.berattelse.
    Creates the bokslut row when the year has transactions but no bokslut; 404 when it has
    neither transactions nor bokslut."""
    _check_year(ar)
    conn = db.get_conn()
    bs = db.rows(conn, "SELECT * FROM bokslut WHERE ar=?", (ar,))
    n_tx = conn.execute("SELECT COUNT(*) c FROM transactions WHERE datum LIKE ?",
                        (f"{ar}-%",)).fetchone()["c"]
    if not bs and not n_tx:
        raise HTTPException(404, f"varken transaktioner eller bokslut finns för {ar}")
    created = False
    if bs:
        ntt = json.loads(bs[0]["ovriga_nyckeltal_json"] or "{}")
        ntt["berattelse"] = body.text
        conn.execute("UPDATE bokslut SET ovriga_nyckeltal_json=? WHERE id=?",
                     (json.dumps(ntt, ensure_ascii=False), bs[0]["id"]))
    else:  # year has transactions but no bokslut: open one so the override has a home
        conn.execute("INSERT INTO bokslut (ar, summa_tillgangar, summa_skulder, resultat, "
                     "ovriga_nyckeltal_json) VALUES (?,?,?,?,?)",
                     (ar, 0.0, 0.0, _resultat_for(conn, ar),
                      json.dumps({"berattelse": body.text}, ensure_ascii=False)))
        created = True
    conn.commit()
    return {"ar": ar, "berattelse": body.text, "skapade_bokslut": created}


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
        raise HTTPException(409, f"bokslut för {body.ar} finns redan")
    return db.rows(conn, "SELECT * FROM bokslut WHERE id=?", (cur.lastrowid,))[0]


@router.get("/bokslut")
def list_bokslut():
    return {"items": db.rows(db.get_conn(), "SELECT * FROM bokslut ORDER BY ar")}
