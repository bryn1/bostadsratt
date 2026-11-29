"""Exact kalkyl formula unit tests (pure domain, no I/O). Hand-computed expectations."""
import pytest
from app import domain

UNITS = [{"id": 1, "areal_m2": 50.0}, {"id": 2, "areal_m2": 50.0}]  # sum_areal = 100
BOKSLUT = [{"ar": 2024, "summa_tillgangar": 20_100_000.0, "summa_skulder": 2_000_000.0,
            "resultat": -1000.0, "ovriga_nyckeltal_json": "{}"}]
ANT = {"ranta": 0.035, "buffert_pct": 5.0, "underhall_per_m2_year": 10.0}


def tx(d, belopp, r, k):
    return {"datum": d, "belopp": float(belopp), "riktning": r, "kategori": k}


TXS = [
    tx("2024-01-01", 500, "inflow", "avgift"), tx("2024-02-01", 5500, "inflow", "avgift"),
    tx("2024-01-15", 1200, "outflow", "drift_el_vatten"),
    tx("2024-01-20", 600, "outflow", "stad"),
    tx("2024-01-25", 200, "outflow", "sophamtning"),      # drift = 2000
    tx("2024-03-10", 1000, "outflow", "underhall"),
    tx("2024-04-01", 600, "outflow", "forvaltning"),
    tx("2024-04-01", 400, "outflow", "skatt_fastighet"),
    tx("2023-06-01", 999999, "outflow", "ovrigt"),        # other year: must be ignored
]


def test_kalkyl_exact_formula():
    k = domain.kalkyl(TXS, UNITS, BOKSLUT, ANT)
    # base = 2000 + 1000 + (10*100) + 600 + 400 + 0.035*2_000_000 = 75_000
    # rek = 75_000 / 100 / 12 * 1.05 = 65.625
    assert k["rek_avgift_m2_man"] == pytest.approx(65.625)
    per = k["kostnad_per_m2_man"]
    assert per["drift"] == pytest.approx(2000 / 1200, abs=1e-4)
    assert per["underhall"] == pytest.approx(1000 / 1200, abs=1e-4)
    assert per["planerat_underhall"] == pytest.approx(1000 / 1200, abs=1e-4)
    assert per["forvaltning"] == pytest.approx(600 / 1200, abs=1e-4)
    assert per["skatt"] == pytest.approx(400 / 1200, abs=1e-4)
    assert per["ranta"] == pytest.approx(70_000 / 1200, abs=1e-4)
    assert per["buffer"] == pytest.approx(sum(per[k2] for k2 in
                                   ("drift", "underhall", "planerat_underhall", "forvaltning",
                                    "skatt", "ranta")) * 0.05, abs=1e-3)
    assert per["total"] == pytest.approx(k["rek_avgift_m2_man"], abs=1e-3)
    assert k["nuvarande_snitt_avgift_m2_man"] == pytest.approx(6000 / 1200, abs=1e-3)


def test_rantesensitivitet_pm1pp():
    k = domain.kalkyl(TXS, UNITS, BOKSLUT, ANT)
    r = k["ransensitivitet"]
    # ranta term ± 0.01*2M = ±20_000 -> ±20_000/1200*1.05
    assert r["oforandrad"] == pytest.approx(65.625)
    assert r["minus_1pp"] == pytest.approx(55_000 / 1200 * 1.05)
    assert r["plus_1pp"] == pytest.approx(95_000 / 1200 * 1.05)


def test_prognos_5ar():
    k = domain.kalkyl(TXS, UNITS, BOKSLUT, ANT)
    p = k["prognos_5ar"]
    assert len(p) == 5 and p[0]["ar"] == 2025
    # intakter 6000 oforandrad; kost 4000*1.02 = 4080; res = 1920; lan = 2M - 960
    assert p[0]["intakter"] == pytest.approx(6000)
    assert p[0]["kostnader"] == pytest.approx(4080)
    assert p[0]["resultat"] == pytest.approx(1920)
    assert p[0]["laneskuld"] == pytest.approx(2_000_000 - 960)
    assert p[4]["kostnader"] == pytest.approx(4000 * 1.02 ** 5)


def test_redovisning_grouping():
    doc = domain.redovisning(2024, TXS, BOKSLUT, UNITS, {"namn": "BRF Test"})
    rr = dict((r["rad"], r["belopp"]) for r in doc["resultatrakning"])
    assert rr["Avgifter"] == pytest.approx(6000)
    assert rr["Drift"] == pytest.approx(2000)
    assert rr["Summa kostnader"] == pytest.approx(4000)
    assert rr["Resultat"] == pytest.approx(2000)
    assert [r["rad"] for r in doc["balansrakning"]] == \
        ["Summa tillgångar", "Summa eget kapital", "Summa skulder"]
    assert doc["jamforelse"]["prior_year"]  # 2023-tx finns -> jamforelse under 'prior_year'
    assert "2023" not in doc["jamforelse"]  # contract key is 'prior_year', not the year number


def test_engangsinvesteringar_utesluts_ur_rekommendationen():
    # MC 12904.11: en engångsinvestering (belopp >= INVESTERINGS_GRANS = 50 000) är
    # ALDRIG återkommande underhåll. Två underhall-rowdar 40 000 + 60 000: endast
    # 40 000 går in i underhall-termen; 60 000 visas som engangsinvesteringar.
    t = TXS + [tx("2024-05-01", 40000, "outflow", "underhall"),
               tx("2024-06-01", 60000, "outflow", "underhall")]
    k = domain.kalkyl(t, UNITS, BOKSLUT, ANT)
    # term = övriga 1 000 + 40 000 (ej 60 000):
    assert k["kostnad_per_m2_man"]["underhall"] == pytest.approx(41_000 / 1200, abs=1e-4)
    # rek = (75 000 + 40 000) / 1200 * 1.05 — 60 000:an amorteras EJ i rekommendationen:
    assert k["rek_avgift_m2_man"] == pytest.approx(115_000 / 1200 * 1.05)
    assert k["engangsinvesteringar"] == {"belopp_kr": 60000.0, "antal": 1}


def test_engangsinvesteringar_grans_ar_inklusive_50000():
    # Boundary (samma tröskel som granskning investeringar): exakt 50 000 ÄR
    # engångsinvestering; 49 999 är återkommande underhåll.
    t = TXS + [tx("2024-05-01", 50000, "outflow", "underhall"),
               tx("2024-06-01", 49999, "outflow", "underhall")]
    k = domain.kalkyl(t, UNITS, BOKSLUT, ANT)
    assert k["kostnad_per_m2_man"]["underhall"] == pytest.approx((1000 + 49999) / 1200, abs=1e-4)
    assert k["engangsinvesteringar"] == {"belopp_kr": 50000.0, "antal": 1}


def test_prognos_negativt_resultat_okar_ej_lanet():
    # Base-year result < 0: amortization must floor to 0 — a loss never grows the loan.
    neg = [tx("2024-01-01", 100, "inflow", "avgift"),
           tx("2024-01-15", 5000, "outflow", "ranta")]
    p = domain.kalkyl(neg, UNITS, BOKSLUT, ANT)["prognos_5ar"]
    assert all(row["resultat"] < 0 for row in p)
    # laneskuld stays pinned at the bokslut level (2M): never amortized, never grown.
    assert all(row["laneskuld"] == pytest.approx(2_000_000) for row in p)


def test_berattelse_override_stannar_i_sit_ar():
    # N2: an override stored in year X's bokslut row affects ONLY year X's redovisning.
    # Later years BORROW the row's balance numbers but keep the generated template text.
    bs = [{"ar": 2024, "summa_tillgangar": 20_100_000.0, "summa_skulder": 18_400_000.0,
           "resultat": 1000.0,
           "ovriga_nyckeltal_json": '{"berattelse": "Override for 2024."}'}]
    t2 = [tx("2024-01-01", 100, "inflow", "avgift"), tx("2025-01-01", 200, "inflow", "avgift")]
    foren = {"namn": "BRF Test"}
    assert domain.redovisning(2024, t2, bs, UNITS, foren)["forvaltningsberattelse"] == \
        "Override for 2024."
    for ar in (2025, 2026):
        d = domain.redovisning(ar, t2, bs, UNITS, foren)
        assert "Override" not in d["forvaltningsberattelse"]
        assert "BRF Test" in d["forvaltningsberattelse"]  # generated template
        # the numeric borrow from the 2024 row still applies (only the TEXT is gated):
        assert d["balansrakning"][0]["belopp"] == pytest.approx(20_100_000.0)
        assert d["balansrakning"][2]["belopp"] == pytest.approx(18_400_000.0)
