"""/api/members + /api/rights CRUD."""
import sqlite3
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from . import db

router = APIRouter(prefix="/api", tags=["members"])


class MemberIn(BaseModel):
    fornamn: str
    efternamn: str
    telefon: str | None = None
    epost: str | None = None
    inflyttad_date: str


class RightIn(BaseModel):
    unit_id: int
    member_id: int
    fr_o_t: str
    t_o_m: str | None = None


@router.get("/members")
def list_members():
    conn = db.get_conn()
    items = db.rows(conn, "SELECT * FROM members ORDER BY id")
    for m in items:
        m["units"] = [r["beteckning"] for r in conn.execute(
            "SELECT u.beteckning FROM rights r JOIN units u ON u.id=r.unit_id "
            "WHERE r.member_id=? AND r.t_o_m IS NULL", (m["id"],))]
    return {"items": items}


@router.post("/members", status_code=201)
def create_member(body: MemberIn):
    conn = db.get_conn()
    cur = conn.execute("INSERT INTO members (fornamn, efternamn, telefon, epost, inflyttad_date) "
                       "VALUES (?,?,?,?,?)",
                       (body.fornamn, body.efternamn, body.telefon, body.epost,
                        body.inflyttad_date))
    conn.commit()
    return db.rows(conn, "SELECT * FROM members WHERE id=?", (cur.lastrowid,))[0]


@router.put("/members/{mid}")
def update_member(mid: int, body: MemberIn):
    conn = db.get_conn()
    if not db.rows(conn, "SELECT id FROM members WHERE id=?", (mid,)):
        raise HTTPException(404, "medlem finns inte")
    conn.execute("UPDATE members SET fornamn=?, efternamn=?, telefon=?, epost=?, "
                 "inflyttad_date=? WHERE id=?",
                 (body.fornamn, body.efternamn, body.telefon, body.epost, body.inflyttad_date,
                  mid))
    conn.commit()
    return db.rows(conn, "SELECT * FROM members WHERE id=?", (mid,))[0]


@router.delete("/members/{mid}", status_code=204)
def delete_member(mid: int):
    conn = db.get_conn()
    if not db.rows(conn, "SELECT id FROM members WHERE id=?", (mid,)):
        raise HTTPException(404, "medlem finns inte")
    if conn.execute("SELECT COUNT(*) c FROM rights WHERE member_id=?", (mid,)).fetchone()["c"]:
        raise HTTPException(409, "medlemmen refereras av rättighet")
    conn.execute("DELETE FROM members WHERE id=?", (mid,))
    conn.commit()


@router.get("/rights")
def list_rights():
    return {"items": db.rows(db.get_conn(), "SELECT * FROM rights ORDER BY id")}


@router.post("/rights", status_code=201)
def create_right(body: RightIn):
    conn = db.get_conn()
    _check_fk(conn, body.unit_id, body.member_id)
    try:
        cur = conn.execute("INSERT INTO rights (unit_id, member_id, fr_o_t, t_o_m) "
                           "VALUES (?,?,?,?)",
                           (body.unit_id, body.member_id, body.fr_o_t, body.t_o_m))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(400, "felaktigt enhets-id eller medlems-id")
    return db.rows(conn, "SELECT * FROM rights WHERE id=?", (cur.lastrowid,))[0]


def _check_fk(conn, unit_id, member_id):
    for tbl, i, name in (("units", unit_id, "unit_id"), ("members", member_id, "member_id")):
        if not db.rows(conn, f"SELECT id FROM {tbl} WHERE id=?", (i,)):
            raise HTTPException(400, f"{name} finns inte")


@router.put("/rights/{rid}")
def update_right(rid: int, body: RightIn):
    conn = db.get_conn()
    if not db.rows(conn, "SELECT id FROM rights WHERE id=?", (rid,)):
        raise HTTPException(404, "rättighet finns inte")
    _check_fk(conn, body.unit_id, body.member_id)
    conn.execute("UPDATE rights SET unit_id=?, member_id=?, fr_o_t=?, t_o_m=? WHERE id=?",
                 (body.unit_id, body.member_id, body.fr_o_t, body.t_o_m, rid))
    conn.commit()
    return db.rows(conn, "SELECT * FROM rights WHERE id=?", (rid,))[0]


@router.delete("/rights/{rid}", status_code=204)
def delete_right(rid: int):
    conn = db.get_conn()
    if not db.rows(conn, "SELECT id FROM rights WHERE id=?", (rid,)):
        raise HTTPException(404, "rättighet finns inte")
    conn.execute("DELETE FROM rights WHERE id=?", (rid,))
    conn.commit()
