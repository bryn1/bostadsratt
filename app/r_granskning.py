"""/api/granskning GET — read-only investment & cost-reasonableness review (domain.granskning)."""
from fastapi import APIRouter, HTTPException
from . import db, domain
from .r_kalkyl import _assumptions

router = APIRouter(prefix="/api/granskning", tags=["granskning"])


@router.get("")
def get_granskning(fran: int | None = None, till: int | None = None):
    """Standard = alla år med data. fran/till klipper perioden; fel ordning -> 422."""
    if fran is not None and till is not None and fran > till:
        raise HTTPException(422, "fran får inte vara större än till")
    conn = db.get_conn()
    return domain.granskning(
        db.rows(conn, "SELECT * FROM transactions"),
        db.rows(conn, "SELECT * FROM units"),
        db.rows(conn, "SELECT * FROM bokslut"),
        _assumptions(conn), fran=fran, till=till)
