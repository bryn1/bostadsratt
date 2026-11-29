"""PURE domain logic (no I/O): kalkyl formula + redovisning assembly. Rows are plain dicts."""
import json

_DRIFT_KATS = ("drift_el_vatten", "stad", "sophamtning")
_KOST_KATS = _DRIFT_KATS + ("skatt_fastighet", "ranta", "forvaltning", "underhall",
                            "planerat_underhall", "ovrigt")

# Delad tröskel (MC 12904.11): outflow-row i underhållskategori med belopp
# >= INVESTERINGS_GRANS är ENGÅNGSINVESTERING, inte återkommande underhåll.
# ANVÄNDS AV BÅDA: kalkyl (undantas rek-termen, visas som engangsinvesteringar)
# och granskning (investeringar-listan) — en enda literal, inga dubbletter.
INVESTERINGS_GRANS = 50000
_INVESTERINGS_KATS = ("underhall", "planerat_underhall")


def _sum_cat(txs, kat, riktning):
    return sum(t["belopp"] for t in txs
               if t["kategori"] == kat and t["riktning"] == riktning)


def kalkyl(txs, units, bokslut, antaganden):
    """GET /api/kalkyl body. THE pinned formula (ARCHITECTURE.md §Kalkyl).

    Återkommande-only (MC 12904.11): engångsinvesteringar (outflow underhall/
    planerat_underhall, belopp >= INVESTERINGS_GRANS) undantas underhall-termen
    och visas i stället under nyckeln "engangsinvesteringar"."""
    ar = max(b["ar"] for b in bokslut) if bokslut else None
    base = [t for t in txs if ar and t["datum"].startswith(str(ar))]
    sum_areal = sum(u["areal_m2"] for u in units) or 1.0
    laneskuld = max(bokslut, key=lambda b: b["ar"])["summa_skulder"] if bokslut else 0.0
    ranta, buffert = antaganden["ranta"], antaganden["buffert_pct"]
    drift = sum(_sum_cat(base, k, "outflow") for k in _DRIFT_KATS)
    # Engångsinvesteringar — samma tröskel som granskning investeringar: basårets
    # outflow-row i underhållskategori med belopp >= INVESTERINGS_GRANS är en
    # engångspost, ALDRIG återkommande underhåll (visas, amorteras ej).
    engangsinvesteringar = [t for t in base
                            if t["riktning"] == "outflow"
                            and t["kategori"] in _INVESTERINGS_KATS
                            and t["belopp"] >= INVESTERINGS_GRANS]
    del_base = {
        "drift": drift,
        "underhall": sum(t["belopp"] for t in base
                         if t["riktning"] == "outflow" and t["kategori"] == "underhall"
                         and t["belopp"] < INVESTERINGS_GRANS),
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
        "engangsinvesteringar": {"belopp_kr": round(sum(t["belopp"]
                                                        for t in engangsinvesteringar), 2),
                                 "antal": len(engangsinvesteringar)},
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
    override = None
    if bs and bs["ar"] == ar:  # N2: a berattelse override belongs to ITS OWN bokslut year
        # only; a later year that BORROWS this row's balance keeps the generated template.
        override = json.loads(bs.get("ovriga_nyckeltal_json") or "{}").get("berattelse")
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


# ---- Granskning (GET /api/granskning) — READ-ONLY analys, samma disciplin ovan ----------------
#
# Deterministiska regler (pinned, frontend bygger mot detta kontrakt):
#   investeringar   = outflow, kategori underhall|planerat_underhall,
#                     belopp >= INVESTERINGS_GRANS, per år (delad tröskel med kalkyl).
#   Riktmarke-band  (kr/m2): drift [350,600]/ar, underhall [100,250]/ar (underhall +
#                     planerat_underhall), forvaltning [4,10]/man. Overridas via
#                     assumptions.ovriga_json.riktmarken (samma nycklar, [lo,hi]).
#                     Värde utanför bandet -> bedomning "avvikelse" + anmärkning
#                     (allvar "allvarlig" om värdet > 1,5 x övre gräns, eljes "varning");
#                     kategori med 0 kronor under året -> "saknar_data".
#   Per-m2-mått delas med arean; per-mån-mått med area*12 (oförändrat årstal, som kalkyl).
#   laneskuld_kr    = bokslut.summa_skulder för EXAKT det året, annars null ( lånar ej siffra).
#   Anmärkningar (mönsterflaggor över periodens transaktioner):
#     SAKNAR_REFERENS        outflow >= 20 000 och referens null                     -> varning
#     RUNDAT_BELOPP          outflow >= 50 000 och belopp % 10 000 == 0              -> info
#     UTSLINGAR_ARETS_SLUT   outflow, datum >= YYYY-12-15, belopp >= 50 000          -> varning
#     KATEGORI_KONCENTRATION en utflödeskategori-år: enpost > 40 % av kategorins årssumma
#                            och årssumman >= 100 000                               -> varning
#     ATERKOMMANDE_ENGANGSPOST samma beskrivning (casefold) + samma belopp >= 3 olika
#                            kalendermånader, kategori != avgift                    -> varning
#   Textsträngarna är neutrala sakprosa-svenska: flaggorna pekar på MÖNSTER, aldrig på
#   personer — underlaget måste alltid kontrolleras (se begransningar).

_RIKTMARKEN_DEFAULT = {"drift_kr_m2_ar": [350.0, 600.0],
                       "underhall_kr_m2_ar": [100.0, 250.0],
                       "forvaltning_kr_m2_man": [4.0, 10.0]}
_BEGRANSNINGAR = [
    "Systemet har inget leverantörsfält — leverantören kan inte kontrolleras i databasen.",
    "Inga fakturakopior eller avtal finns i systemet; anmärkningarna är mönsterflaggor, "
    "inte anklagelser.",
    "Riktmärken och beloppsgränser är generella schabloner — styrelsen bedömer vad som är "
    "rimligt för föreningen.",
]


def _kr(x):
    """Belopp som svensk heltalsformat: '520 000' (mellanslag som tusentalsavgränsare)."""
    return f"{round(x):,}".replace(",", " ")


def _band(value, lo_hi):
    lo, hi = lo_hi
    return "ok" if lo <= value <= hi else "avvikelse"


def _riktmarken(antaganden):
    out = {k: [float(a), float(b)] for k, (a, b) in _RIKTMARKEN_DEFAULT.items()}
    ov = ((antaganden or {}).get("ovriga") or {}).get("riktmarken") or {}
    for k in out:
        v = ov.get(k)
        if (isinstance(v, (list, tuple)) and len(v) == 2
                and all(isinstance(x, (int, float)) for x in v) and v[0] <= v[1]):
            out[k] = [float(v[0]), float(v[1])]
    return out


def granskning(txs, units, bokslut, antaganden, fran=None, till=None):
    """GET /api/granskning — investerings- och kostnadsskalighetsgranskning.
    fran/tillval: standard = alla år som har transaktioner. Ren funktion, inga I/O."""
    area = sum(u["areal_m2"] for u in units) or 1.0
    ar_alla = sorted({int(t["datum"][:4]) for t in txs if len(t["datum"]) >= 4})
    period = {"fran": fran if fran is not None else (ar_alla[0] if ar_alla else None),
              "till": till if till is not None else (ar_alla[-1] if ar_alla else None)}
    marken = _riktmarken(antaganden)
    anm, per_year = [], []
    for ar in [y for y in ar_alla if (period["fran"] is None or y >= period["fran"])
                                and (period["till"] is None or y <= period["till"])]:
        ytx = [t for t in txs if t["datum"][:4] == str(ar)]
        out = [t for t in ytx if t["riktning"] == "outflow"]
        infl = sum(t["belopp"] for t in ytx if t["riktning"] == "inflow")
        utfl = sum(t["belopp"] for t in out)
        drift = sum(_sum_cat(ytx, k, "outflow") for k in _DRIFT_KATS)
        uh = _sum_cat(ytx, "underhall", "outflow") + _sum_cat(ytx, "planerat_underhall", "outflow")
        forv = _sum_cat(ytx, "forvaltning", "outflow")
        res = round(infl - utfl, 2)
        met = {"drift_kr_m2_ar": round(drift / area, 2),
               "underhall_kr_m2_ar": round(uh / area, 2),
               "forvaltning_kr_m2_man": round(forv / area / 12, 2)}
        bed = {}
        for namn, mkey, tot in (("drift", "drift_kr_m2_ar", drift),
                               ("underhall", "underhall_kr_m2_ar", uh),
                               ("forvaltning", "forvaltning_kr_m2_man", forv)):
            if tot == 0:
                bed[namn] = "saknar_data"
                continue
            bed[namn] = _band(met[mkey], marken[mkey])
            if bed[namn] == "avvikelse":
                lo, hi = marken[mkey]
                enhet = "m2/man" if mkey.endswith("_man") else "m2/ar"
                anm.append({"allvar": "allvarlig" if met[mkey] > 1.5 * hi else "varning",
                            "regel": f"RIKTMARKE_{namn.upper()}", "ar": ar,
                            "transaktion_id": None, "belopp": None,
                            "text": (f"{namn.capitalize()} {_kr(met[mkey])} kr/{enhet} ligger "
                                     f"utanför riktmärket {_kr(lo)}–{_kr(hi)} kr/{enhet} "
                                     f"({_kr(area)} m2, {ar}).")})
        bs = next((b for b in bokslut if b["ar"] == ar), None)
        per_year.append({"ar": ar,
                         "avgift_kr_m2_man": round(_sum_cat(ytx, "avgift", "inflow") / area / 12, 2),
                         **met,
                         "kostnad_kr_m2_ar": round(utfl / area, 2),
                         "resultat_kr": res, "resultat_kr_m2_ar": round(res / area, 2),
                         "laneskuld_kr": bs["summa_skulder"] if bs else None,
                         "investeringar": [{"id": t["id"], "datum": t["datum"],
                                            "belopp": t["belopp"],
                                            "beskrivning": t.get("beskrivning"),
                                            "referens": t.get("referens")}
                                           for t in sorted(out, key=lambda t: (t["datum"], t["id"]))
                                           if t["kategori"] in _INVESTERINGS_KATS
                                           and t["belopp"] >= INVESTERINGS_GRANS],
                         "bedomning": bed})
        # --- postflaggor (mönster, inte anklagelser) ---
        for t in sorted(out, key=lambda t: (t["datum"], t["id"])):
            b, d = t["belopp"], t["datum"]
            if b >= 20000 and not t.get("referens"):
                anm.append({"allvar": "varning", "regel": "SAKNAR_REFERENS", "ar": ar,
                            "transaktion_id": t["id"], "belopp": b,
                            "text": f"Belopp {_kr(b)} kr utan referens — kontrollera "
                                    f"fakturaunderlag ({d})."})
            if b >= 50000 and b % 10000 == 0:
                anm.append({"allvar": "info", "regel": "RUNDAT_BELOPP", "ar": ar,
                            "transaktion_id": t["id"], "belopp": b,
                            "text": f"Belopp {_kr(b)} kr är jämnt runt till tiotusental — "
                                    f"kontrollera att det motsvarar fakturerat underlag ({d})."})
            if d >= f"{ar}-12-15" and b >= 50000:
                anm.append({"allvar": "varning", "regel": "UTSLINGAR_ARETS_SLUT", "ar": ar,
                            "transaktion_id": t["id"], "belopp": b,
                            "text": f"Utbetalning {_kr(b)} kr den {d} i slutet av december — "
                                    f"kontrollera leveranstid och fakturodatum."})
        kat_tot = {}
        for t in out:
            kat_tot[t["kategori"]] = kat_tot.get(t["kategori"], 0) + t["belopp"]
        for t in sorted(out, key=lambda t: (t["datum"], t["id"])):
            tot = kat_tot[t["kategori"]]
            if tot >= 100000 and t["belopp"] > 0.4 * tot:
                anm.append({"allvar": "varning", "regel": "KATEGORI_KONCENTRATION", "ar": ar,
                            "transaktion_id": t["id"], "belopp": t["belopp"],
                            "text": f"Post om {_kr(t['belopp'])} kr utgör "
                                    f"{round(t['belopp'] / tot * 100)} % av kategori "
                                    f"{t['kategori']} {ar} (totalt {_kr(tot)} kr) — "
                                    f"hög koncentration, kontrollera underlaget."})
        grp = {}
        for t in out:
            if t["kategori"] != "avgift" and t.get("beskrivning"):
                grp.setdefault((t["beskrivning"].casefold(), t["belopp"]), []).append(t)
        for (_, b), ts in sorted(grp.items(), key=lambda kv: (min(x["id"] for x in kv[1]))):
            manader = sorted({t["datum"][:7] for t in ts})
            if len(manader) > 2:
                f = min(ts, key=lambda t: (t["datum"], t["id"]))
                anm.append({"allvar": "varning", "regel": "ATERKOMMANDE_ENGANGSPOST",
                            "ar": int(f["datum"][:4]), "transaktion_id": f["id"], "belopp": b,
                            "text": f"Belopp {_kr(b)} kr med beskrivning "
                                    f"\"{f['beskrivning']}\" bokfört {len(manader)} olika "
                                    f"månader ({', '.join(manader)}) — kan vara återkommande "
                                    f"arbete som hör till drift i stället för engångspost."})
    anm.sort(key=lambda a: (a["ar"], a["regel"], a["transaktion_id"] or 0))
    return {"period": period, "riktmarken": marken, "per_year": per_year,
            "anmarkningar": anm, "begransningar": list(_BEGRANSNINGAR)}
