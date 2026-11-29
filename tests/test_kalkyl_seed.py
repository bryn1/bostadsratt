"""Kalkyl mot kanoniska demo-seedet (MC 12904.11): ONLY recurring costs drive the fee.

Live TestClient mot /api/kalkyl med dev-only /api/seed/reset som deterministisk bas —
etablerat fillokalt BOSTADSRATT_DB-mönster (test_api.py / test_granskning.py)."""
import os
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)
_TEST_DB = _ROOT / ".tmp" / "test_kalkyl_seed.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["BOSTADSRATT_DB"] = str(_TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def _fresh_kalkyl():
    assert client.post("/api/seed/reset").json() == {"ok": True}
    r = client.get("/api/kalkyl")
    assert r.status_code == 200
    return r.json()


def test_seed_rek_lander_i_realistiska_bandet():
    # Fixat: rek byggs enbart pa aterkommande kostnad. Före fixet = 79,39 (nonsens,
    # ty seedsade engangsinvesteringar 1 075 000 kr "amorterades" som underhall).
    k = _fresh_kalkyl()
    assert 30 <= k["rek_avgift_m2_man"] <= 60
    assert k["nuvarande_snitt_avgift_m2_man"] == 40.0  # seedaret 2024: 40 kr/m2


def test_seed_engangsinvesteringar_visar_basarets_tunga_poster():
    k = _fresh_kalkyl()
    # Basar 2024, samma tröskel som granskning investeringar (>= 50 000):
    # "Fasadrenovering — slutbetalning" 520 000 + "Byte fönster väster" 495 000 —
    # OCH den seedsade "Underhåll 2024-09" 60 000 som ocksa passerar tröskeln.
    assert k["engangsinvesteringar"] == {"belopp_kr": 60000.0 + 520000.0 + 495000.0,
                                         "antal": 3}


def test_seed_underhall_termen_ar_bara_aterkommande():
    k = _fresh_kalkyl()
    # I underhall-termen kvarstar blotta aterkommande "Underhåll 2024-03" 40 000:
    assert k["kostnad_per_m2_man"]["underhall"] == round(40000 / 2400 / 12, 4)
