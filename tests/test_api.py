"""Live-server contract tests (TestClient) per docs/ARCHITECTURE.md API table.

Isolated DB: BOSTADSRATT_DB points at .tmp/test_api.db (fresh per run), so the dev
database and a running server are never touched.
"""
import os
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
os.makedirs(_ROOT / ".tmp", exist_ok=True)
_TEST_DB = _ROOT / ".tmp" / "test_api.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["BOSTADSRATT_DB"] = str(_TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_units_list_36_and_sums():
    r = client.get("/api/units")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 36
    assert sum(u["areal_m2"] for u in items) == 2400
    assert sum(u["area_tal"] for u in items) == 10000


def test_units_crud_and_dup_409():
    body = {"beteckning": "1/1", "area_tal": 100, "areal_m2": 40.0, "rum": 2, "vaning": 1,
            "upplatelsetyp": "tvva"}
    assert client.post("/api/units", json=body).status_code == 409
    body["beteckning"] = "9/9"
    r = client.post("/api/units", json=body)
    assert r.status_code == 201
    uid = r.json()["id"]
    body["areal_m2"] = 41.0
    assert client.put(f"/api/units/{uid}", json=body).json()["areal_m2"] == 41.0
    assert client.delete(f"/api/units/{uid}").status_code == 204
    assert client.get(f"/api/units/{uid}").status_code in (404, 405)  # no GET-by-id in contract
    assert client.put("/api/units/99999", json=body).status_code == 404


def test_units_delete_409_when_referenced():
    assert client.delete("/api/units/1").status_code == 409  # seeded rights reference it


def test_members_list_with_units():
    items = client.get("/api/members").json()["items"]
    assert len(items) == 10
    assert all("units" in m for m in items)
    assert items[0]["units"]
    mid = items[0]["id"]
    assert client.delete(f"/api/members/{mid}").status_code == 409  # referenced by right


def test_tx_crud_and_422():
    good = {"datum": "2026-02-01", "belopp": 500.0, "riktning": "outflow",
            "kategori": "ovrigt", "beskrivning": "test"}
    r = client.post("/api/transactions", json=good)
    assert r.status_code == 201
    tid = r.json()["id"]
    good["belopp"] = -5
    assert client.post("/api/transactions", json=good).status_code == 422
    assert client.put(f"/api/transactions/{tid}", json=good).status_code == 422
    good["belopp"] = 600.0
    assert client.put(f"/api/transactions/{tid}", json=good).json()["belopp"] == 600.0
    assert client.delete(f"/api/transactions/{tid}").status_code == 204
    assert client.delete(f"/api/transactions/{tid}").status_code == 404


def test_tx_filters_and_sums_2024():
    r = client.get("/api/transactions", params={"ar": 2024}).json()
    assert r["sum_inflow"] == round(2400 * 40 * 12 + 24000, 2)  # avgift + övriga (demo)
    r2 = client.get("/api/transactions", params={"ar": 2024, "rikting": "inflow",
                                                 "kategori": "avgift"}).json()
    assert len(r2["items"]) == 36 * 12
    assert all(t["datum"].startswith("2024") for t in r2["items"])
    enhet = client.get("/api/units").json()["items"][0]["id"]
    r3 = client.get("/api/transactions", params={"ar": 2024, "enhet": enhet}).json()
    assert all(t["unit_id"] == enhet for t in r3["items"])


def test_bulk_avgift_201_then_409():
    r = client.post("/api/transactions/bulk-avgift",
                    json={"manad": "2026-01", "pris_per_m2": 4.50})
    assert r.status_code == 201 and r.json()["created"] == 36
    assert client.post("/api/transactions/bulk-avgift",
                       json={"manad": "2026-01", "pris_per_m2": 4.50}).status_code == 409
    booked = client.get("/api/transactions", params={"manad": "2026-01"}).json()["items"]
    assert sum(t["belopp"] for t in booked) == round(2400 * 4.50, 2)
    assert all(t["beskrivning"] == "Avgift 2026-01" for t in booked)
    for t in booked:  # cleanup: keep 2026 empty for later tests
        client.delete(f"/api/transactions/{t['id']}")


def test_kalkyl_keys():
    k = client.get("/api/kalkyl").json()
    for key in ("kostnad_per_m2_man", "rek_avgift_m2_man", "nuvarande_snitt_avgift_m2_man",
                "ransensitivitet", "prognos_5ar", "antaganden"):
        assert key in k
    assert k["rek_avgift_m2_man"] > 0
    assert set(k["ransensitivitet"]) == {"minus_1pp", "oforandrad", "plus_1pp"}
    assert k["ransensitivitet"]["minus_1pp"] < k["ransensitivitet"]["plus_1pp"]
    assert len(k["prognos_5ar"]) == 5
    # pinned formula re-check on seeded data: base year 2024
    assert k["nuvarande_snitt_avgift_m2_man"] == round(2400 * 40 * 12 / 2400 / 12, 4)


def test_redovisning_2024_rows():
    d = client.get("/api/redovisning/2024").json()
    assert d["ar"] == 2024
    rr = {r["rad"]: r["belopp"] for r in d["resultatrakning"]}
    assert rr["Avgifter"] == round(2400 * 40 * 12, 2)
    assert rr["Övriga intäkter"] == 24000.0
    assert rr["Summa intäkter"] == round(2400 * 40 * 12 + 24000, 2)
    assert rr["Resultat"] == round(rr["Summa intäkter"] - rr["Summa kostnader"], 2)
    # seed cycle 2: 2024 bär granskningsdemo-investeringarna (520 t + 495 t) -> negativt resultat
    assert -900_000 < rr["Resultat"] < -800_000
    assert len(d["balansrakning"]) == 3
    assert {"resultat_per_m2", "eget_kapital_per_m2", "belaningsgrad"} <= set(d["nyckeltal"])
    assert "Syrsan" in d["forvaltningsberattelse"]
    assert "prior_year" in d["jamforelse"]  # F3: contract key, not the year number
    assert d["jamforelse"]["prior_year"]  # 2023-tx finns -> icke-tom jämförelse


def test_redovisning_exports():
    j = client.get("/api/redovisning/2024/export.json")
    assert j.status_code == 200
    assert "attachment" in j.headers["content-disposition"]
    assert j.json()["ar"] == 2024
    c = client.get("/api/redovisning/2024/export.csv")
    assert "attachment" in c.headers["content-disposition"]
    lines = c.text.strip().splitlines()
    assert lines[0] == "del,rad,belopp"
    assert any(line.startswith("resultaträkn") or "Avgifter" in line for line in lines)


def test_csv_import():
    csv_body = (
        "datum,belopp,riktning,kategori,beskrivning,enhet,referens\n"
        "2026-06-01,1000,inflow,ovriga_intakter,Import 1,1/1,REF-1\n"
        "2026-06-02,-5,outflow,ovrigt,Dålig,-,\n"
        "2026-06-03,200,outflow,ovrigt,Fel enhet,7/7,\n"
    )
    r = client.post("/api/import/transactions.csv",
                    files={"file": ("t.csv", csv_body.encode(), "text/csv")})
    assert r.status_code == 200
    body = r.json()
    assert body["imported"] == 1
    assert len(body["skipped"]) == 2
    got = client.get("/api/transactions", params={"manad": "2026-06"}).json()["items"]
    assert len(got) == 1 and got[0]["unit_id"] == 1 and got[0]["referens"] == "REF-1"
    client.delete(f"/api/transactions/{got[0]['id']}")


def test_bokslut_post_and_dup():
    body = {"ar": 2025, "summa_tillgangar": 200.0, "summa_skulder": 100.0,
            "resultat": 50.0, "ovriga_nyckeltal_json": "{\"demo\": false}"}
    assert client.post("/api/bokslut", json=body).status_code == 201
    assert client.post("/api/bokslut", json=body).status_code == 409
    assert {b["ar"] for b in client.get("/api/bokslut").json()["items"]} == {2023, 2024, 2025}


def test_assumptions_put_and_seed_reset():
    a = client.get("/api/assumptions").json()
    assert (a["ranta"], a["buffert_pct"], a["underhall_per_m2_year"]) == (0.035, 5.0, 55.0)
    body = {"ranta": 0.04, "buffert_pct": 6.0, "underhall_per_m2_year": 60.0}
    r = client.put("/api/assumptions", json=body)
    assert r.status_code == 200 and r.json()["ranta"] == 0.04
    assert client.get("/api/kalkyl").json()["antaganden"]["buffert_pct"] == 6.0
    assert client.put("/api/assumptions", json={"ranta": -1, "buffert_pct": 0,
                                                "underhall_per_m2_year": 0}).status_code == 422
    assert client.post("/api/seed/reset").json() == {"ok": True}
    a2 = client.get("/api/assumptions").json()
    assert (a2["ranta"], a2["buffert_pct"]) == (0.035, 5.0)
    assert len(client.get("/api/units").json()["items"]) == 36  # re-seeded, bokslut back
    assert {b["ar"] for b in client.get("/api/bokslut").json()["items"]} == {2023, 2024}


# --- F4: editable förvaltningsberättelse ----------------------------------------

def test_berattelse_roundtrip_existing_year():
    text = "Påkörd berättelse för 2024 — styrelsens ord."
    r = client.put("/api/redovisning/2024/berattelse", json={"text": text})
    assert r.status_code == 200
    assert r.json()["berattelse"] == text
    assert r.json()["skapade_bokslut"] is False  # 2024-bokslut fanns redan
    # GET redovisning returns the STORED text, not the template.
    assert client.get("/api/redovisning/2024").json()["forvaltningsberattelse"] == text
    # round-trip through the JSON export too
    assert client.get("/api/redovisning/2024/export.json").json()["forvaltningsberattelse"] == text


def test_berattelse_creates_bokslut_for_tx_only_year():
    # 2025 has transactions but (after seed) no bokslut row -> PUT must open one.
    text = "Fri text för 2025 innan bokslut upprättats."
    assert 2025 not in {b["ar"] for b in client.get("/api/bokslut").json()["items"]}
    r = client.put("/api/redovisning/2025/berattelse", json={"text": text})
    assert r.status_code == 200 and r.json()["skapade_bokslut"] is True
    assert {b["ar"] for b in client.get("/api/bokslut").json()["items"]} == {2023, 2024, 2025}
    assert client.get("/api/redovisning/2025").json()["forvaltningsberattelse"] == text


def test_berattelse_404_when_no_tx_and_no_bokslut():
    r = client.put("/api/redovisning/2019/berattelse", json={"text": "nada"})
    assert r.status_code == 404
    assert "2019" in r.json()["detail"]


# --- Tester F1: strict ISO date + bulk month validation -------------------------

def test_tx_strict_iso_date_422():
    for bad in ("2024-13-45", "2024-06-31", "2024-6-1", "20240601", "2024-02-30", ""):
        payload = {"datum": bad, "belopp": 100.0, "riktning": "outflow", "kategori": "ovrigt"}
        assert client.post("/api/transactions", json=payload).status_code == 422, bad
    good = {"datum": "2026-03-01", "belopp": 100.0, "riktning": "outflow", "kategori": "ovrigt"}
    r = client.post("/api/transactions", json=good)
    assert r.status_code == 201
    tid = r.json()["id"]
    assert client.put(f"/api/transactions/{tid}",
                      json={**good, "datum": "2026-13-01"}).status_code == 422
    client.delete(f"/api/transactions/{tid}")


def test_bulk_avgift_manad_month_range_422():
    for bad in ("2026-13", "2026-00", "2026-1", "20261", "2026-6-1", "2026-AB"):
        assert client.post("/api/transactions/bulk-avgift",
                           json={"manad": bad, "pris_per_m2": 40.0}).status_code == 422, bad
    ok = client.post("/api/transactions/bulk-avgift",
                     json={"manad": "2027-06", "pris_per_m2": 40.0})
    assert ok.status_code == 201 and ok.json()["created"] == 36
    for t in client.get("/api/transactions", params={"manad": "2027-06"}).json()["items"]:
        client.delete(f"/api/transactions/{t['id']}")


def test_csv_import_bad_date_skipped_not_booked():
    body = (
        "datum,belopp,riktning,kategori,beskrivning,enhet,referens\n"
        "2024-13-45,1000,inflow,ovriga_intakter,Bad date,-,X\n"   # invalid calendar date
        "2024-06-31,1000,inflow,ovriga_intakter,Bad day,-,Y\n"    # June has 30 days
        "2027-05-01,1000,inflow,ovriga_intakter,Good,1/1,Z\n"     # valid
    )
    r = client.post("/api/import/transactions.csv",
                    files={"file": ("t.csv", body.encode(), "text/csv")})
    assert r.status_code == 200
    out = r.json()
    assert out["imported"] == 1 and len(out["skipped"]) == 2
    assert all("datum" in s["reason"] for s in out["skipped"])
    got = client.get("/api/transactions", params={"manad": "2027-05"}).json()["items"]
    assert len(got) == 1 and got[0]["referens"] == "Z"
    client.delete(f"/api/transactions/{got[0]['id']}")


# --- N1: manad-parametern tar både YYYY-MM och månadsnummer 1–12 -------------------

def test_manad_filter_number_and_yyyy_mm():
    r = client.get("/api/transactions", params={"ar": 2024, "manad": 6})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and all(t["datum"].startswith("2024-06") for t in items)
    r2 = client.get("/api/transactions", params={"manad": "2024-06"})
    assert {t["id"] for t in r2.json()["items"]} == {t["id"] for t in items}
    r3 = client.get("/api/transactions", params={"manad": "12"}).json()["items"]
    assert all(t["datum"][5:7] == "12" for t in r3) and len(r3) > len(items)


def test_manad_filter_bad_values_422():
    for bad in ("13", "0", "-1", "2024-13", "2024-00", "abc", "2024-6", "6.5", "202406"):
        r = client.get("/api/transactions", params={"manad": bad})
        assert r.status_code == 422, bad
