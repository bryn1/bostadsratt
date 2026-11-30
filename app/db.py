"""SQLite init + connection helper + idempotent seed for BRF Syrsan (contract: docs/ARCHITECTURE.md)."""
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS units (
  id INTEGER PRIMARY KEY, beteckning TEXT NOT NULL UNIQUE,
  area_tal INTEGER NOT NULL,
  areal_m2 REAL NOT NULL, rum INTEGER NOT NULL, vaning INTEGER NOT NULL,
  upplatelsetyp TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
  id INTEGER PRIMARY KEY, fornamn TEXT NOT NULL, efternamn TEXT NOT NULL,
  telefon TEXT, epost TEXT, inflyttad_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rights (
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
  member_id INTEGER NOT NULL REFERENCES members(id),
  fr_o_t TEXT NOT NULL, t_o_m TEXT
);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY, datum TEXT NOT NULL, belopp REAL NOT NULL CHECK (belopp > 0),
  riktning TEXT NOT NULL CHECK (riktning IN ('inflow','outflow')),
  kategori TEXT NOT NULL CHECK (kategori IN
    ('avgift','ovriga_intakter',
     'skatt_fastighet','ranta','drift_el_vatten','stad','sophamtning',
     'forvaltning','underhall','planerat_underhall','ovrigt')),
  beskrivning TEXT, unit_id INTEGER REFERENCES units(id), referens TEXT
);
CREATE TABLE IF NOT EXISTS bokslut (
  id INTEGER PRIMARY KEY, ar INTEGER NOT NULL UNIQUE,
  summa_tillgangar REAL NOT NULL, summa_skulder REAL NOT NULL,
  resultat REAL NOT NULL, ovriga_nyckeltal_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS assumptions (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  ranta REAL NOT NULL,
  buffert_pct REAL NOT NULL,
  underhall_per_m2_year REAL NOT NULL,
  ovriga_json TEXT NOT NULL DEFAULT '{}'
);
"""

FORENING = {
    "namn": "BRF Syrsan i Helsingborg",
    "orgnr": "743000-2076",
    "adress": "Klockaregatan 2 b, 252 49 Helsingborg",
    "registrerad_ar": 1942,
}

# 6 våning x 6 enheter, per-våning-summer = 400 m2 -> totalt exakt 2400 m2.
_SEED_AREAS = [
    [32, 50, 66, 74, 88, 90], [34, 48, 68, 72, 86, 92], [33, 52, 65, 75, 87, 88],
    [35, 46, 67, 73, 90, 89], [31, 54, 69, 71, 85, 90], [35, 55, 70, 65, 87, 88],
]
_SEED_MEMBERS = [
    ("Anna", "Lindqvist", "070-123 45 67", "anna.lindqvist@example.se", "2015-08-01"),
    ("Erik", "Nilsson", "070-234 56 78", "erik.nilsson@example.se", "2016-03-15"),
    ("Maria", "Johansson", "070-345 67 89", "maria.johansson@example.se", "2017-09-01"),
    ("Karl", "Eriksson", "070-456 78 90", "karl.eriksson@example.se", "2018-01-10"),
    ("Sofia", "Andersson", "070-567 89 01", "sofia.andersson@example.se", "2019-05-20"),
    ("Lars", "Persson", "070-678 90 12", "lars.persson@example.se", "2020-11-02"),
    ("Ingrid", "Svensson", "070-789 01 23", "ingrid.svensson@example.se", "2021-04-06"),
    ("Oskar", "Gustafsson", "070-890 12 34", "oskar.gustafsson@example.se", "2022-08-15"),
    ("Elsa", "Olsson", "070-901 23 45", "elsa.olsson@example.se", "2023-10-01"),
    ("Nils", "Larsson", "070-012 34 56", "nils.larsson@example.se", "2025-02-01"),
]
_AVGIFT_PRIS = {2023: 37.0, 2024: 40.0, 2025: 43.0}  # kr/m2/man — verklig BRF-nivå (30–50)
_AREAL_TOTAL = sum(sum(row) for row in _SEED_AREAS)
# Granskningsdemo (cycle 2): utflöden som triggar mönsterflaggorna i /api/granskning —
# (datum, belopp, kategori, beskrivning, referens). Allt fabricerad demo, " (demo)"-suffix.
_GRANSKNING_SEED = [
    ("2023-06-01", 96000.0, "forvaltning", "Ombudservice 2023 (demo)", "FAKT-2023-064"),
    ("2023-09-15", 480000.0, "underhall", "Stambyte vägar, etapp 1 (demo)", "FAKT-2023-118"),
    ("2024-05-12", 520000.0, "underhall", "Fasadrenovering — slutbetalning (demo)", None),
    ("2024-12-20", 495000.0, "underhall", "Byte fönster väster (demo)", "FAKT-2024-203"),
    ("2025-03-18", 62500.0, "underhall", "Extra arbete plåtslagare (demo)", "FAKT-2025-071"),
    ("2025-05-14", 62500.0, "underhall", "Extra arbete plåtslagare (demo)", "FAKT-2025-112"),
    ("2025-08-19", 62500.0, "underhall", "Extra arbete plåtslagare (demo)", "FAKT-2025-166"),
]


def db_path():
    return os.environ.get(
        "BOSTADSRATT_DB",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "bostadsratt.db"))


_init_done = set()


def publish_mode() -> bool:
    """Publish posture: PUBLISH_MODE=1, read per call (door.py door_token() idiom, MC 12962)."""
    return os.environ.get("PUBLISH_MODE") == "1"


def get_conn():
    path = db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    if path not in _init_done:
        conn.executescript(SCHEMA)
        # MC 12962: i publiceringsläge (PUBLISH_MODE=1) är auto-seedet avstängt —
        # en ny db förblir tom, endast verklig data publiceras.
        if (not publish_mode()
                and conn.execute("SELECT COUNT(*) c FROM units").fetchone()["c"] == 0):
            seed(conn)
        conn.commit()
        _init_done.add(path)
    return conn


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def typ(areal):
    return "etta" if areal <= 35 else "tvva" if areal <= 55 else "treva" if areal <= 75 else "fyra"


def seed(conn):
    """Idempotent-by-guard demo seed: every row carries ' (demo)' / demo:true."""
    # units: area_tal proportional to areal, SUM = 10000 (largest-remainder fixup)
    flat = [(v, i, a) for v, row in enumerate(_SEED_AREAS, 1) for i, a in enumerate(row, 1)]
    raw = [(a * 10000) / _AREAL_TOTAL for _, _, a in flat]
    tal = [int(r) for r in raw]
    for j in sorted(range(len(raw)), key=lambda j: raw[j] - tal[j], reverse=True)[: 10000 - sum(tal)]:
        tal[j] += 1
    for k, (v, i, a) in enumerate(flat):
        conn.execute(
            "INSERT INTO units (beteckning, area_tal, areal_m2, rum, vaning, upplatelsetyp) "
            "VALUES (?,?,?,?,?,?)",
            (f"{v}/{i}", tal[k], float(a), {"etta": 1, "tvva": 2, "treva": 3, "fyra": 4}[typ(a)],
             v, typ(a)))
    unit_ids = {u["beteckning"]: u["id"] for u in rows(conn, "SELECT id, beteckning FROM units")}
    for k, m in enumerate(_SEED_MEMBERS):
        cur = conn.execute("INSERT INTO members (fornamn, efternamn, telefon, epost, inflyttad_date) "
                           "VALUES (?,?,?,?,?)", m)
        conn.execute("INSERT INTO rights (unit_id, member_id, fr_o_t, t_o_m) VALUES (?,?,?,NULL)",
                     (unit_ids[f"{k // 6 + 1}/{k % 6 + 1}"], cur.lastrowid, m[4]))
    _seed_tx(conn, unit_ids)
    for d, belopp, kat, beskr, ref in _GRANSKNING_SEED:
        conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning, "
                     "referens) VALUES (?,?,?,?,?,?)",
                     (d, belopp, "outflow", kat, beskr, ref))
    # bokslut: resultat följer den såddade tx; EK = tillg - skuld (2023: 1,70 M, 2024: 2,05 M).
    conn.execute("INSERT INTO bokslut (ar, summa_tillgangar, summa_skulder, resultat, "
                 "ovriga_nyckeltal_json) VALUES (?,?,?,?,?)",
                 (2023, 20100000.0, 18400000.0, _resultat(conn, 2023), '{"demo": true}'))
    conn.execute("INSERT INTO bokslut (ar, summa_tillgangar, summa_skulder, resultat, "
                 "ovriga_nyckeltal_json) VALUES (?,?,?,?,?)",
                 (2024, 20350000.0, 18300000.0, _resultat(conn, 2024), '{"demo": true}'))
    conn.execute("INSERT INTO assumptions (id, ranta, buffert_pct, underhall_per_m2_year, ovriga_json) "
                 "VALUES (1, 0.035, 5.0, 55.0, ?)",
                 (__import__("json").dumps({**FORENING, "demo": True}),))


def _resultat(conn, ar):
    r = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN riktning='inflow' THEN belopp ELSE -belopp END),0) s "
        "FROM transactions WHERE datum LIKE ?", (f"{ar}%",)).fetchone()["s"]
    return round(r, 2)


def _seed_tx(conn, unit_ids):
    units = rows(conn, "SELECT id, areal_m2 FROM units ORDER BY id")
    for ar, pris in _AVGIFT_PRIS.items():
        for mo in range(1, 13):
            datum = f"{ar}-{mo:02d}-01"
            for u in units:
                conn.execute(
                    "INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning, "
                    "unit_id, referens) VALUES (?,?,?,?,?,?,?)",
                    (datum, round(u["areal_m2"] * pris, 2), "inflow", "avgift",
                     f"Avgift {ar}-{mo:02d} (demo)", u["id"], f"DEMO-AVG-{ar}-{mo:02d}"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 52500.0, "outflow", "ranta", f"Ränta {ar}-{mo:02d} (demo)"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 8000.0, "outflow", "drift_el_vatten",
                          f"El & vatten {ar}-{mo:02d} (demo)"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 3000.0, "outflow", "stad", f"Stad {ar}-{mo:02d} (demo)"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 1500.0, "outflow", "sophamtning",
                          f"Sophämtning {ar}-{mo:02d} (demo)"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 2000.0, "inflow", "ovriga_intakter",
                          f"Övrig intäkt {ar}-{mo:02d} (demo)"))
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (datum, 500.0, "outflow", "ovrigt", f"Övrig kostnad {ar}-{mo:02d} (demo)"))
            if mo % 3 == 1:
                conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                             "VALUES (?,?,?,?,?)",
                             (datum, 15000.0, "outflow", "skatt_fastighet",
                              f"Fastighetsavgift Q{(mo + 2) // 3} {ar} (demo)"))
                conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                             "VALUES (?,?,?,?,?)",
                             (datum, 20000.0, "outflow", "forvaltning",
                              f"Förvaltning Q{(mo + 2) // 3} {ar} (demo)"))
        for mo, belopp in ((3, 40000.0), (9, 60000.0)):  # scattered underhåll ≈ 100 k/år
            conn.execute("INSERT INTO transactions (datum, belopp, riktning, kategori, beskrivning) "
                         "VALUES (?,?,?,?,?)",
                         (f"{ar}-{mo:02d}-15", belopp, "outflow", "underhall",
                          f"Underhåll {ar}-{mo:02d} (demo)"))


def reset(conn):
    for t in ("transactions", "rights", "members", "units", "bokslut", "assumptions"):
        conn.execute(f"DELETE FROM {t}")
    seed(conn)
    conn.commit()
