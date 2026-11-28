"""/api/import/transactions.csv, /api/assumptions, /api/seed/reset (dev only)."""
import csv
import io
import re
from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field
from . import db
from .r_tx import KAT
import typing

router = APIRouter(prefix="/api", tags=["import"])
_KATS = set(typing.get_args(KAT))
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@router.post("/import/transactions.csv")
async def import_csv(file: UploadFile):
    """Multipart CSV: datum,belopp,riktning,kategori,beskrivning,enhet,referens."""
    text = (await file.read()).decode("utf-8-sig")
    conn = db.get_conn()
    units = {u["beteckning"]: u["id"] for u in db.rows(conn, "SELECT id, beteckning FROM units")}
    imported, skipped, seen = 0, [], 0
    for rec in csv.DictReader(io.StringIO(text)):
        seen += 1
        rowno = seen + 1  # header is row 1
        err = _validate(rec, units)
        if err:
            skipped.append({"row": rowno, "reason": err})
            continue
        try:
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, "
                         "beskrivning, unit_id, referens) VALUES (?,?,?,?,?,?,?)",
                         (rec["datum"].strip(), float(rec["belopp"]), rec["riktning"].strip(),
                          rec["kategori"].strip(), (rec.get("beskrivning") or "").strip() or None,
                          units.get((rec.get("enhet") or "").strip()),
                          (rec.get("referens") or "").strip() or None))
            imported += 1
        except Exception as e:  # defensive: a bad row never aborts the import
            skipped.append({"row": rowno, "reason": str(e)})
    conn.commit()
    return {"imported": imported, "skipped": skipped}


def _validate(rec, units):
    if not rec.get("datum") or not _DATE.match(rec["datum"].strip()):
        return "datum saknas eller fel format (YYYY-MM-DD)"
    try:
        if float(rec.get("belopp") or 0) <= 0:
            return "belopp mäste vara > 0"
    except ValueError:
        return "belopp är inte ett tal"
    if rec.get("riktning", "").strip() not in ("inflow", "outflow"):
        return "riktning mäste vara inflow eller outflow"
    if rec.get("kategori", "").strip() not in _KATS:
        return "okand kategori"
    enhet = (rec.get("enhet") or "").strip()
    if enhet and enhet not in units:
        return f"enhet {enhet} finns inte"
    return None


class AntagandenIn(BaseModel):
    ranta: float = Field(ge=0)
    buffert_pct: float = Field(ge=0)
    underhall_per_m2_year: float = Field(ge=0)


@router.get("/assumptions")
def get_assumptions():
    return db.rows(db.get_conn(), "SELECT * FROM assumptions WHERE id=1")[0]


@router.put("/assumptions")
def put_assumptions(body: AntagandenIn):
    conn = db.get_conn()
    conn.execute("UPDATE assumptions SET ranta=?, buffert_pct=?, underhall_per_m2_year=? "
                 "WHERE id=1", (body.ranta, body.buffert_pct, body.underhall_per_m2_year))
    conn.commit()
    return db.rows(conn, "SELECT * FROM assumptions WHERE id=1")[0]


@router.post("/seed/reset")
def seed_reset():
    """DEV ONLY: wipes all rows and re-seeds the demo dataset."""
    db.reset(db.get_conn())
    return {"ok": True}
