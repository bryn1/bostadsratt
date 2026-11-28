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
    assert r["sum_inflow"] == round(2400 * 3.90 * 12 + 24000, 2)  # avgift + ovriga (demo)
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
    assert k["nuvarande_snitt_avgift_m2_man"] == round(2400 * 3.90 * 12 / 2400 / 12, 4)


def test_redovisning_2024_rows():
    d = client.get("/api/redovisning/2024").json()
    assert d["ar"] == 2024
    rr = {r["rad"]: r["belopp"] for r in d["resultatrakning"]}
    assert rr["Avgifter"] == round(2400 * 3.90 * 12, 2)
    assert rr["Övriga intäkter"] == 24000.0
    assert rr["Summa intäkter"] == round(2400 * 3.90 * 12 + 24000, 2)
    assert rr["Resultat"] == round(rr["Summa intäkter"] - rr["Summa kostnader"], 2)
    assert len(d["balansrakning"]) == 3
    assert {"resultat_per_m2", "eget_kapital_per_m2", "belaningsgrad"} <= set(d["nyckeltal"])
    assert "Syrsan" in d["forvaltningsberattelse"]
    assert "2023" in d["jamforelse"]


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
    assert (a["ranta"], a["buffert_pct"], a["underhall_per_m2_year"]) == (0.035, 5.0, 50.0)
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
