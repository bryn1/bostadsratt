"""PURE domain logic (no I/O): kalkyl formula + redovisning assembly. Rows are plain dicts."""
import json

_DRIFT_KATS = ("drift_el_vatten", "stad", "sophamtning")
_KOST_KATS = _DRIFT_KATS + ("skatt_fastighet", "ranta", "forvaltning", "underhall",
                            "planerat_underhall", "ovrigt")


def _sum_cat(txs, kat, riktning):
    return sum(t["belopp"] for t in txs
               if t["kategori"] == kat and t["riktning"] == riktning)


def kalkyl(txs, units, bokslut, antaganden):
    """GET /api/kalkyl body. THE pinned formula (ARCHITECTURE.md §Kalkyl)."""
    ar = max(b["ar"] for b in bokslut) if bokslut else None
    base = [t for t in txs if ar and t["datum"].startswith(str(ar))]
    sum_areal = sum(u["areal_m2"] for u in units) or 1.0
    laneskuld = max(bokslut, key=lambda b: b["ar"])["summa_skulder"] if bokslut else 0.0
    ranta, buffert = antaganden["ranta"], antaganden["buffert_pct"]
    drift = sum(_sum_cat(base, k, "outflow") for k in _DRIFT_KATS)
    del_base = {
        "drift": drift,
        "underhall": _sum_cat(base, "underhall", "outflow"),
        "planerat_underhall": antaganden["underhall_per_m2_year"] * sum_areal,
        "forvaltning": _sum_cat(base, "forvaltning", "outflow"),
        "skatt": _sum_cat(base, "skatt_fastighet", "outflow"),
    }

    def rek(r):  # kr/m2/man, julaformeln: sum / area / 12 * (1 + buffert/100)
        total = sum(del_base.values()) + r * laneskuld
        return total / sum_areal / 12 * (1 + buffert / 100)

    per_m2 = {k: v / sum_areal / 12 for k, v in del_base.items()}
    per_m2["ranta"] = ranta * laneskuld / sum_areal / 12
    per_m2["buffer"] = sum(per_m2.values()) * buffert / 100
    per_m2["total"] = sum(per_m2.values())
    intakter = _sum_cat(base, "avgift", "inflow")
    kostnader = sum(_sum_cat(base, k, "outflow") for k in _KOST_KATS)
    prognos, lk, res = [], laneskuld, None
    for i in range(1, 6):
        k_ = kostnader * 1.02 ** i
        res = intakter - k_
        # Amortize only a POSITIVE result: a loss must never grow the loan.
        lk = max(lk - max(res, 0.0) * 0.5, 0)
        prognos.append({"ar": (ar or 0) + i, "intakter": intakter, "kostnader": k_,
                        "resultat": res, "laneskuld": lk})
    return {
        "kostnad_per_m2_man": {k: round(v, 4) for k, v in per_m2.items()},
        "rek_avgift_m2_man": round(rek(ranta), 4),
        "nuvarande_snitt_avgift_m2_man": round(intakter / sum_areal / 12, 4),
        "ransensitivitet": {"minus_1pp": round(rek(ranta - 0.01), 4),
                            "oforandrad": round(rek(ranta), 4),
                            "plus_1pp": round(rek(ranta + 0.01), 4)},
        "prognos_5ar": prognos,
        "antaganden": antaganden,
    }


def _rr(txs):
    """Resultaträkning rows [{"rad","belopp"}] for a set of tx (grouping is the contract)."""
    def n(x):
        return round(x, 2)
    def r(rad, x):
        return {"rad": rad, "belopp": n(x)}
    intakter = [r("Avgifter", _sum_cat(txs, "avgift", "inflow")),
                r("Övriga intäkter", _sum_cat(txs, "ovriga_intakter", "inflow"))]
    kostnader = [r("Fastighetsavgift", _sum_cat(txs, "skatt_fastighet", "outflow")),
                 r("Räntekostnader", _sum_cat(txs, "ranta", "outflow")),
                 r("Drift", sum(_sum_cat(txs, k, "outflow") for k in _DRIFT_KATS)),
                 r("Underhåll", _sum_cat(txs, "underhall", "outflow")),
                 r("Planerat underhåll", _sum_cat(txs, "planerat_underhall", "outflow")),
                 r("Förvaltning", _sum_cat(txs, "forvaltning", "outflow")),
                 r("Övrigt", _sum_cat(txs, "ovrigt", "outflow"))]
    si = sum(x["belopp"] for x in intakter)
    sk = sum(x["belopp"] for x in kostnader)
    return intakter + [r("Summa intäkter", si)] + kostnader + \
           [r("Summa kostnader", sk), r("Resultat", si - sk)]


def redovisning(ar, txs, bokslut, units, forening):
    """Full redovisning document per ARCHITECTURE.md §Redovisning assembly."""
    year_tx = [t for t in txs if t["datum"].startswith(str(ar))]
    rr = _rr(year_tx)
    resultat = next(r["belopp"] for r in rr if r["rad"] == "Resultat")
    bs = max((b for b in bokslut if b["ar"] <= ar), key=lambda b: b["ar"], default=None)
    tillg = bs["summa_tillgangar"] if bs else 0.0
    skuld = bs["summa_skulder"] if bs else 0.0
    ek = tillg - skuld
    br = [{"rad": "Summa tillgångar", "belopp": round(tillg, 2)},
          {"rad": "Summa eget kapital", "belopp": round(ek, 2)},
          {"rad": "Summa skulder", "belopp": round(skuld, 2)}]
    area = sum(u["areal_m2"] for u in units) or 1.0
    ntt = {"resultat_per_m2": round(resultat / area, 2),
           "eget_kapital_per_m2": round(ek / area, 2),
           "belaningsgrad": round(skuld / tillg, 4) if tillg else None}
    override = json.loads((bs or {}).get("ovriga_nyckeltal_json") or "{}").get("berattelse")
    ber = override or (
        f"{forening.get('namn')} (org.nr {forening.get('orgnr')}), {forening.get('adress')}, "
        f"registrerad {forening.get('registrerad_ar')}. Årets resultat: {resultat:,.0f} kr. "
        f"Eget kapital per kvadratmeter: {ek / area:,.2f} kr/m2. "
        f"Belåningsgrad: {(skuld / tillg * 100) if tillg else 0:.1f} %.")
    jam = {}
    prev = [t for t in txs if t["datum"].startswith(str(ar - 1))]
    if prev:
        jam["prior_year"] = _rr(prev)
    return {"ar": ar, "resultatrakning": rr, "balansrakning": br, "nyckeltal": ntt,
            "forvaltningsberattelse": ber, "jamforelse": jam}
