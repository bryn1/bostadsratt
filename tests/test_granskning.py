"""GET /api/granskning contract tests (live TestClient, isolated db) per ARCHITECTURE.md.

Proves: pinned response shape, seeded flag triggers (SAKNAR_REFERENS 520 000,
RUNDAT_BELOPP 520 000, UTSLINGAR_ARETS_SLUT 495 000, ATERKOMMANDE_ENGANGSPOST 62 500,
KATEGORI_KONCENTRATION 96 000), riktmarke band logic + override, fran/till clipping.
"""
import os
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)
_TEST_DB = _ROOT / ".tmp" / "test_granskning.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["BOSTADSRATT_DB"] = str(_TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402
from app import domain  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def _g(**params):
    # Deterministisk bas: dev-only seed-reset (test-api-filen delar process och kan ha
    # lämnat spår i samma db — båda filerna pekar BOSTADSRATT_DB före första anropet).
    assert client.post("/api/seed/reset").json() == {"ok": True}
    r = client.get("/api/granskning", params=params)
    assert r.status_code == 200
    return r.json()


def _hit(anm, regel, belopp=None):
    return [a for a in anm if a["regel"] == regel and (belopp is None or a["belopp"] == belopp)]


def test_shape_period_riktmarken_per_year_keys():
    g = _g()
    assert g["period"] == {"fran": 2023, "till": 2025}
    assert g["riktmarken"] == {"drift_kr_m2_ar": [350.0, 600.0],
                               "underhall_kr_m2_ar": [100.0, 250.0],
                               "forvaltning_kr_m2_man": [4.0, 10.0]}
    assert [p["ar"] for p in g["per_year"]] == [2023, 2024, 2025]
    p24 = g["per_year"][1]
    assert {"avgift_kr_m2_man", "drift_kr_m2_ar", "underhall_kr_m2_ar",
            "forvaltning_kr_m2_man", "kostnad_kr_m2_ar", "resultat_kr",
            "resultat_kr_m2_ar", "laneskuld_kr", "investeringar",
            "bedomning"} <= set(p24)
    assert p24["avgift_kr_m2_man"] == 40.0
    assert p24["laneskuld_kr"] == 18_300_000.0  # exact-year bokslut
    assert g["per_year"][2]["laneskuld_kr"] is None  # 2025: no bokslut -> null, no borrow
    assert set(p24["bedomning"]) == {"drift", "underhall", "forvaltning"}
    assert all(v in ("ok", "avvikelse", "saknar_data") for v in p24["bedomning"].values())
    assert any("leverant" in s.lower() for s in g["begransningar"])
    assert any("faktura" in s.lower() for s in g["begransningar"])
    assert all(isinstance(s, str) and s for s in g["begransningar"])


def test_investeringar_threshold_and_content():
    g = _g()
    p = {x["ar"]: x for x in g["per_year"]}
    inv24 = {(i["belopp"], i["referens"]) for i in p[2024]["investeringar"]}
    assert (520000.0, None) in inv24 and (495000.0, "FAKT-2024-203") in inv24
    assert any(i["belopp"] == 480000.0 for i in p[2023]["investeringar"])
    for y in p.values():  # contract: only outflow underhall/planerat >= 50 000
        assert all(i["belopp"] >= 50000.0 for i in y["investeringar"])
        assert all(set(i) == {"id", "datum", "belopp", "beskrivning", "referens"}
                   for i in y["investeringar"])


def test_flag_anmarkningar_seeded():
    anm = _g()["anmarkningar"]
    assert _hit(anm, "SAKNAR_REFERENS", 520000.0)
    assert _hit(anm, "RUNDAT_BELOPP", 520000.0)
    ut = _hit(anm, "UTSLINGAR_ARETS_SLUT", 495000.0)
    assert ut and ut[0]["ar"] == 2024
    rec = _hit(anm, "ATERKOMMANDE_ENGANGSPOST", 62500.0)
    assert len(rec) == 1 and rec[0]["allvar"] == "varning" and "2025-03" in rec[0]["text"]
    assert _hit(anm, "KATEGORI_KONCENTRATION", 96000.0)  # ombudservice 2023/forvaltning
    assert all(a["allvar"] in ("info", "varning", "allvarlig") for a in anm)
    assert all(a["text"] and a["regel"] for a in anm)
    # text strings are neutral Swedish factual prose, no accusation words
    texts = " ".join(a["text"] for a in anm).lower()
    assert not any(w in texts for w in ("bedrägeri", "stöld", "fusk"))


def test_riktmarke_bedomning_and_allvar():
    g = _g()
    p = {x["ar"]: x for x in g["per_year"]}
    assert p[2024]["bedomning"]["underhall"] == "avvikelse"  # ~464 kr/m2/ar > 250
    a24 = _hit(g["anmarkningar"], "RIKTMARKE_UNDERHALL", None)
    a24 = [a for a in a24 if a["ar"] == 2024]
    assert a24 and a24[0]["allvar"] == "allvarlig"  # 464 > 1.5 * 250
    assert p[2023]["bedomning"]["drift"] == "avvikelse"  # 62.5 < 350 (below band)
    d23 = [a for a in _hit(g["anmarkningar"], "RIKTMARKE_DRIFT") if a["ar"] == 2023]
    assert d23 and d23[0]["allvar"] == "varning"
    assert p[2023]["bedomning"]["forvaltning"] == "ok"  # ~6.1 kr/m2/man in [4,10]


def test_fran_till_clipping_and_422():
    g = _g(fran=2024, till=2024)
    assert g["period"] == {"fran": 2024, "till": 2024}
    assert [p["ar"] for p in g["per_year"]] == [2024]
    assert not _hit(g["anmarkningar"], "ATERKOMMANDE_ENGANGSPOST", 62500.0)  # 2025 klippt
    r = client.get("/api/granskning", params={"fran": 2025, "till": 2023})
    assert r.status_code == 422


def test_riktmarke_override_pure_domain():
    g = domain.granskning([], [], [], {"ovriga": {"riktmarken": {"drift_kr_m2_ar": [10, 20]}}})
    assert g["riktmarken"]["drift_kr_m2_ar"] == [10.0, 20.0]
    assert g["period"] == {"fran": None, "till": None} and g["per_year"] == []
    # garbage override (lo > hi) keeps the default — never crashes
    g2 = domain.granskning([], [], [], {"ovriga": {"riktmarken": {"drift_kr_m2_ar": [900, 10]}}})
    assert g2["riktmarken"]["drift_kr_m2_ar"] == [350.0, 600.0]


def test_saknar_data_pure_domain():
    txs = [{"datum": "2024-01-01", "belopp": 100.0, "riktning": "inflow", "kategori": "avgift",
            "beskrivning": None, "referens": None, "id": 1}]
    g = domain.granskning(txs, [{"id": 1, "areal_m2": 100.0}], [], {})
    assert g["per_year"][0]["bedomning"] == {"drift": "saknar_data",
                                            "underhall": "saknar_data",
                                            "forvaltning": "saknar_data"}
