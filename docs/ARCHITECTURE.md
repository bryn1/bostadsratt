# ARCHITECTURE — BRF Syrsan admin (PINNED CONTRACT)

Contract for the two parallel builder children (BACKEND owner, FRONTEND owner). Do not
deviate from names, paths, routes, or schemas; ambiguity is resolved in this file. Repo root
`/home/claudecode/bostadsratt`. Stack: Python 3 + FastAPI + uvicorn + stdlib sqlite3; vanilla
ES-module SPA served as static files on the SAME port. No Node build step. Auth: door-gate
via env `SYRSAN_DOOR_TOKEN` (MC 12918, see §Door-gate); env UNSET = open LAN/local mode. Money = REAL SEK. Areas = REAL m².
Errors: FastAPI default shape `{"detail": str}` (404/400/422). Dates ISO `YYYY-MM-DD`.

## File tree + module ownership

| Path | Owner | Concern |
|---|---|---|
| `app/main.py` | BACKEND | FastAPI app; mount routers; serve `/api` + static `web/`; port env `PORT` default **8651**; `if __name__ == "__main__": uvicorn.run(...)` |
| `app/db.py` | BACKEND | sqlite init (create tables, PRAGMA foreign_keys=ON), connection helper, **seed** (36 units, 10 members, demo tx + bokslut — see Seed) |
| `app/domain.py` | BACKEND | PURE functions only (no I/O): kalkyl formula + redovisning assembly from tx rows |
| `app/r_units.py` | BACKEND | `/api/units` CRUD |
| `app/r_members.py` | BACKEND | `/api/members` + `/api/rights` CRUD |
| `app/r_tx.py` | BACKEND | `/api/transactions` CRUD + filters + `/api/transactions/bulk-avgift` |
| `app/r_kalkyl.py` | BACKEND | `/api/kalkyl` GET (calls `domain.py`) |
| `app/r_granskning.py` | BACKEND | `/api/granskning` GET only — read-only investerings- och kostnadsskalighetsgranskning, calls `domain.granskning()` (never writes; MC 12904.8); `fran > till` → 422 |
| `app/r_redovisning.py` | BACKEND | `/api/redovisning/{ar}` + exports + `/api/bokslut` |
| `app/r_import.py` | BACKEND | `/api/import/transactions.csv`, `/api/assumptions`, `/api/seed/reset` |
| `app/door.py` | BACKEND | door-gate middleware (MC 12918): gate ALL routes + static mount on cookie `syrsan_door` == env `SYRSAN_DOOR_TOKEN`; `POST ./door` login, 401 Swedish door page; wired from `app/main.py` (`door.install(app)`) |
| `app/demo_guard.py` | BACKEND | per-visitor token-bucket write guard (MC 2034.2 public-demo parity, MC 12904.14): 10 writes/300 s (`CAPACITY=10`, `WINDOW_SECONDS=300`), mutating methods only; installed ONLY when `SYRSAN_DOOR_TOKEN` is unset (wired from `app/main.py`); body byte-identical to the fleet file `agent-town infra/vm106/hardening/demo_guard.py` (header-only diff) |
| `web/index.html` | FRONTEND | shell: top bar, nav, `#view` mount, loads tokens.css/app.css, `js/router.js` |
| `web/css/tokens.css` | FRONTEND | tokens verbatim from `DESIGN.md` |
| `web/css/app.css` | FRONTEND | layout + component classes per DESIGN.md LAYOUT |
| `web/js/api.js` | FRONTEND | `api(path, opts)` fetch wrapper, JSON, throws `Error(detail)` |
| `web/js/ui.js` | FRONTEND | shared DOM helpers (`el`, `field`, `formDataJson`, drawer dialog `openDrawer`/`closeAllDrawers`, `toast`), sv-SE formatters (`fmtKr`/`fmtKr2`, `fmtM2`, `fmtKrPerM2`, `fmtPct`, `fmtDate`), state components (skeleton/empty/error/loading), `barChart`/`kpiCard` — used by ALL views |
| `web/js/years.js` | FRONTEND | ONE source for "which years exist" (bokslut ∪ tx years, `yearsPresent()`), session-cached, invalidated by mutations that can add a year (`invalidateYears()`, called from `ekonomi.js` after bokföring); every year selector reads it — global ar-select + `ekonomi.js` + `redovisning.js` filters |
| `web/js/router.js` | FRONTEND | hash router, view registry (incl. `#/granskning`) + "Sidan hittades inte" route; global år param `getAr`/`setAr` (localStorage `brf.ar`); year OPTIONS come from `years.js` — router subscribes via `onYearsChanged` to refill the ar-select |
| `web/js/views/oversikt.js` `.../enheter.js` → one file per view (`lahgenheter.js` forbidden; use ascii filenames `units.js`, `members.js`, `economy.js`, `kalkyl.js`, `redovisning.js`) | FRONTEND | one view = one file, `export function render(el, params)` |
| `tests/test_api.py` | BACKEND | live-server contract tests (httpx/TestClient, assert real JSON) |
| `tests/test_kalkyl.py` | BACKEND | domain formula unit tests |
| `tests/conftest.py` · `tests/test_door.py` · `tests/test_demo_guard.py` · `tests/test_granskning.py` · `tests/test_kalkyl_seed.py` | BACKEND | collection posture (door env for the import-time guard condition, MC 12904.14), door-gate both postures + server PUBLISH_MODE fail-closed (MC 12918), DemoWriteGuard install condition + throttle (MC 2034.2), `/api/granskning` contract (MC 12904.8), kalkyl vs canonical seed (MC 12904.11) — all on isolated file-local `BOSTADSRATT_DB` |
| `.gitignore` | either | `.tmp/`, `__pycache__/`, `bostadsratt.db`, `*.db-wal`, `*.db-shm` |
| `DESIGN.md`, `docs/ARCHITECTURE.md`, `.audits/.../PLACEMENT.md` | ARCHITECT | this run |

File hygiene: target ~250 lines/file, HARD ceiling 400 (reason comment at top if exceeded), tests ≤600.

## SQLite DDL (DB file `bostadsratt.db` at repo root; created + seeded on first connect)

```sql
CREATE TABLE units (
  id INTEGER PRIMARY KEY, beteckning TEXT NOT NULL UNIQUE,   -- '1/1' … '6/4'
  area_tal INTEGER NOT NULL,                                  -- andelstal, sum 10000
  areal_m2 REAL NOT NULL, rum INTEGER NOT NULL, vaning INTEGER NOT NULL,
  upplatelsetyp TEXT NOT NULL                                 -- 'etta'|'tvva'|'treva'|'fyra'
);
CREATE TABLE members (
  id INTEGER PRIMARY KEY, fornamn TEXT NOT NULL, efternamn TEXT NOT NULL,
  telefon TEXT, epost TEXT, inflyttad_date TEXT NOT NULL
);
CREATE TABLE rights (
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
  member_id INTEGER NOT NULL REFERENCES members(id),
  fr_o_t TEXT NOT NULL, t_o_m TEXT                              -- NULL = giltig nu
);
CREATE TABLE transactions (
  id INTEGER PRIMARY KEY, datum TEXT NOT NULL, belopp REAL NOT NULL CHECK (belopp > 0),
  riktning TEXT NOT NULL CHECK (rikting IN ('inflow','outflow')),
  kategori TEXT NOT NULL CHECK (kategori IN
    ('avgift','ovriga_intakter',
     'skatt_fastighet','ranta','drift_el_vatten','stad','sophamtning',
     'forvaltning','underhall','planerat_underhall','ovrigt')),
  beskrivning TEXT, unit_id INTEGER REFERENCES units(id), referens TEXT
);
CREATE TABLE bokslut (
  id INTEGER PRIMARY KEY, ar INTEGER NOT NULL UNIQUE,
  summa_tillgangar REAL NOT NULL, summa_skulder REAL NOT NULL,
  resultat REAL NOT NULL, ovriga_nyckeltal_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE assumptions (
  id INTEGER PRIMARY KEY CHECK (id = 1),            -- singleton row, seeded
  ranta REAL NOT NULL,                              -- laners snittraenta, decimal (0.035)
  buffert_pct REAL NOT NULL,                        -- e.g. 5.0
  underhall_per_m2_year REAL NOT NULL,              -- kr/m2/ar for planerat underhall
  ovriga_json TEXT NOT NULL DEFAULT '{}'
);
```

## API contract (all under `/api`; JSON unless noted; list GETs return `{"items": [...]}`)

| Method + path | Body | Response |
|---|---|---|
| GET `/units` | — | items: unit rows |
| POST `/units` | unit w/o id | 201 unit; 409 on beteckning dup |
| PUT `/units/{id}` · DELETE `/units/{id}` | unit / — | unit / 204; 404; DELETE 409 if rights/tx reference it |
| GET `/members` | — | items: member rows (+`units:[beteckning]`) |
| POST `/members` · PUT/DELETE `/members/{id}` | member / — | same pattern |
| GET `/rights` · POST `/rights` · PUT/DELETE `/rights/{id}` | right w/o id / — | same pattern |
| GET `/transactions?ar=&manad=&enhet=&rikting=&kategori=` | — | items + `{"sum_inflow","sum_outflow"}`; `manad` = **YYYY-MM eller månadsnummer 1–12** (NN1: 1–12 matchar månaden i alla år, kombinera med `ar`); ogiltigt → 422 |
| POST `/transactions` · PUT/DELETE `/transactions/{id}` | tx w/o id / — | same pattern; belopp>0 else 422 |
| POST `/transactions/bulk-avgift` | `{"manad":"YYYY-MM","pris_per_m2":N}` | 201 `{"created":N}` one avgift tx per unit (belopp = areal_m2*pris, beskrivning `"Avgift YYYY-MM"`); 409 if manad already booked |
| GET `/kalkyl` | — | see Kalkyl response below |
| GET `/granskning?fran=&till=` | — | see **Granskning** below (read-only analys) |
| GET `/redovisning/{ar}` | — | `{"ar","resultatrakning":[{rad,belopp}],"balansrakning":[...],"nyckeltal":{...},"forvaltningsberattelse":str,"jamforelse":{prior_year:[...]}}` |
| PUT `/redovisning/{ar}/berattelse` | `{"text":str}` | `{ar,berattelse,skapade_bokslut}`; 404 if no tx+bokslut for `ar`; override giltigt ENDAST för `ar` (N2) |
| GET `/redovisning/{ar}/export.json` · `.csv` | — | full doc / RR+BR rows CSV, `Content-Disposition: attachment` |
| POST `/bokslut` · GET `/bokslut` | bokslut w/o id (JSON import) / — | 201 row / items |
| POST `/import/transactions.csv` | multipart file `file` (header: `datum,belopp,riktning,kategori,beskrivning,enhet,referens`) | `{"imported":N,"skipped":[{row,reason}]}`; enhet matched by beteckning |
| GET `/assumptions` · PUT `/assumptions` | — / full assumptions | assumptions row |
| POST `/seed/reset` | — | `{"ok":true}` — dev-only, wipes + re-seeds (doc: dev only) |

## Kalkyl (GET /api/kalkyl → computed in domain.py from last full bokslut/år + assumptions)

Exact formula (this is THE pinned business rule):

```
rek_avgift_m2_man = (drift + underhall + planerat_underhall + forvaltning + skatt_fastighet
                     + ranta * laneskuld_next_year_est)
                    / sum_areal / 12 * (1 + buffert_pct/100)
```

`drift` = drift_el_vatten + stad + sophamtning; `laneskuld_next_year_est` = bokslut.summa_skulder
(latest ar); `planerat_underhall` in this term = `underhall_per_m2_year * sum_areal`;
`sum_areal` = SUM(units.areal_m2). `underhall` i denna term = **ONLY recurring rows**: outflow
kategori underhall med `belopp < INVESTERINGS_GRANS` (50 000 kr — delad konstant i `domain.py`,
SAMMA tröskel som granskning investeringar). Engångsinvesteringar >= 50 000 (kategori
underhall|planerat_underhall) är ALDRIG återkommande underhåll: de undantas rek-termen
(buffern följer med — den gäller återkommande total; `prognos_5ar`-beräkningen är
oförändrad) och visas i stället under
`"engangsinvesteringar"` — displayad kontext, ej i formeln (MC 12904.11). Response:

```json
{"kostnad_per_m2_man":{"drift":..,"underhall":..,"planerat_underhall":..,"forvaltning":..,
 "skatt":..,"ranta":..,"buffer":..,"total":..},
 "rek_avgift_m2_man":.., "nuvarande_snitt_avgift_m2_man":..,
 "engangsinvesteringar":{"belopp_kr":..,"antal":N},
 "ransensitivitet":{"minus_1pp":..,"oforandrad":..,"plus_1pp":..},
 "prognos_5ar":[{"ar":..,"intakter":..,"kostnader":..,"resultat":..,"laneskuld":..}],
 "antaganden":{...assumptions...}}
```

Prognos: intäkter = avgiftsintäkter föregående år (oförändrad avgift), kostnader +2%/år,
`laneskuld_{n+1} = max(0, laneskuld_n − max(0, resultat_n)*0.5)` — ENDAST ett POSITIVT resultat
amortiserar; ett negativt resultat ökar aldrig lånet (amortiseringsbeloppet golvas till 0).
All arithmetic pure in `domain.py`.

## Redovisning assembly (domain.py, grouping is the contract)

Resultaträkning rows from `transactions` filtered by year → categories map to lines:
avgift+ovriga_intakter → **Summa intäkter** (rows Avgifter, Övriga intäkter);
skatt_fastighet → Fastighetsavgift; ranta → Räntekostnader; drift_el_vatten+stad+sophamtning →
Drift; underhall → Underhåll; planerat_underhall → Planerat underhåll; förvaltning → Förvaltning;
ovrigt → Övrigt. Then Summa kostnader, Resultat. Balansräkning from `bokslut` for the year +
resultat: tillgångar/skulder/eget kapital. Nyckeltal: resultat/m², eget kapital/m², belåningsgrad
(skulder/tillgångar). Förvaltningsberättelse: templated Swedish text (föreningens uppgifter från
seed, årets resultat, kostnad/m², nyckeltal) — editable override stored in `ovriga_nyckeltal_json.berattelse`.
**Override-isolering (N2):** override:t gäller ENDAST det år vars egen bokslutsrad det lagrats i
(`bs["ar"] == ar`); ett senare år som lånar bokslutets balanssiffror behåller malltexten.
Jämförelse: same assembly for ar-1 if tx exist.

## Granskning (GET /api/granskning) — tillagd MC 12904.8, read-only analys

Investerings- och kostnadsskalighetsgranskning. Ren funktionsberäkning i `domain.py`
(`granskning(txs, units, bokslut, antaganden, fran, till)`) — skriver aldrig i DB.
`?fran=&till=` klipper perioden; standard = alla år med transaktioner; `fran > till` → 422.
Pinnat svarskontrakt (fronten bygger mot detta):

```json
{"period":{"fran":2023,"till":2025},
 "riktmarken":{"drift_kr_m2_ar":[350,600],"underhall_kr_m2_ar":[100,250],
               "forvaltning_kr_m2_man":[4,10]},
 "per_year":[{"ar":Y,"avgift_kr_m2_man":N,"drift_kr_m2_ar":N,"underhall_kr_m2_ar":N,
              "forvaltning_kr_m2_man":N,"kostnad_kr_m2_ar":N,"resultat_kr":N,
              "resultat_kr_m2_ar":N,"laneskuld_kr":N|null,
              "investeringar":[{"id":N,"datum":"YYYY-MM-DD","belopp":N,"beskrivning":S,
                                "referens":S|null}],
              "bedomning":{"drift":"ok|avvikelse|saknar_data","underhall":"...",
                           "forvaltning":"..."}}],
 "anmarkningar":[{"allvar":"info|varning|allvarlig","regel":S,"ar":Y,
                  "transaktion_id":N|null,"belopp":N|null,"text":S}],
 "begransningar":[S, "..."]}
```

Deterministiska regler (kanon: kommentaren i `domain.py` §Granskning):
`investeringar` = outflow kategori underhall|planerat_underhall med belopp ≥ 50 000 per år.
Riktmärken (kr/m²; override via `assumptions.ovriga_json.riktmarken`, ogiltig override ignoreras):
värde utanför band → `avvikelse` + anmärkning (allvar `allvarlig` om > 1,5× övre gräns annars
`varning`); kategori med 0 kr → `saknar_data`. `laneskuld_kr` = bokslut EXAKT året, annars null.
Anmärkningar (mönsterflaggor): SAKNAR_REFERENS (utflöde ≥ 20 000, referens null),
RUNDAT_BELOPP (utflöde ≥ 50 000, jämnt 10 000-tal), UTSLINGAR_ARETS_SLUT (utflöde ≥ 50 000,
datum ≥ YYYY-12-15), KATEGORI_KONCENTRATION (enpost > 40 % av kategori-år, årssumma ≥ 100 000),
ATERKOMMANDE_ENGANGSPOST (samma beskrivning casefold + samma belopp ≥ 3 skilda månader,
kategori ≠ avgift). Texterna är neutral svensk sakprosa — flaggorna pekar på mönster, aldrig på
personer; `begransningar` säger alltid att leverantörsfält och fakturakopior saknas i systemet.

## Seed (db.py, idempotent — only when units table empty)

- Förening: BRF Syrsan i Helsingborg, org.nr 743000-2076, Klockaregatan 2 b, 252 49 Helsingborg,
  reg. 1942 — stored in assumptions.ovriga_json + redovisning template.
- **36 units**: beteckning `1/1–1/6, 2/1–2/6, … 6/1–6/4` (6+6+6+6+6+6 → adjust: 6 floors × 6 =
  36 exactly via 1/1–6/6 pattern; keep realistic: floors 1–6, 6 per floor labeled x/1–x/6).
  Areas realistic: ettor 31–35, tvåor 45–55, trevor 65–75, fyror 85–95 m²; **total ≈ 2400 m²**;
  area_tal proportional, sums to 10000.
- **10 members** linked via rights (names Swedish, inflyttad 2015–2025).
- **Transactions 2023–01-01 → 2025-12-31**: 12 months × 3 yr: avgift per unit/mån (area×**37 kr/m²
  2023, ×40 2024, ×43 2025** — verklig BRF-nivå 30–50, alltså ≈ 1 152 000 kr avgiftsintäkter 2024).
  Outflows plausibla (2024): ränta 630 000 (lån 18 M @3,5 %), fastighetsskatt 60 000 (kvartal),
  drift_el_vatten+stad+sophamtning ≈150 000/mån samlat (el 8 000 + stad 3 000 + soph 1 500 = 12 500
  /mån), förvaltning ≈80 000 (20 000 × 4 kvartal), underhåll ≈100 000 spritt (40 000 + 60 000),
  övrigt litet (500/mån = 6 000), planerat_underhall 0. Övriga intäkter 2 000/mån = 24 000.
  → **Resultat 2024 ≈ +150 000 kr** (lätt positivt, amorterbart).
- **bokslut 2023 + 2024**: 2023 tillgångar 20 100 000 / skulder 18 400 000 (EK 1 700 000);
  2024 tillgångar 20 350 000 / skulder 18 300 000 (EK 2 050 000); resultat = beräknat ur sådd tx.
- **assumptions**: ranta 0.035, buffert_pct 5.0, underhall_per_m2_year 55.
  **Every seeded row: beskrivning suffixed " (demo)"** / ovriga_nyckeltal_json `"demo":true`.
- **Granskningsdemo (tillagd MC 12904.8, fabricerade demo-rader, " (demo)"-suffix)**: 2023
  "Stambyte vägar, etapp 1" 480 000 (underhall, FAKT-2023-118) + "Ombudservice 2023" 96 000
  (forvaltning); 2024 "Fasadrenovering — slutbetalning" 520 000 (underhall, referens null) +
  "Byte fönster väster" 495 000 (underhall, 2024-12-20); 2025 "Extra arbete plåtslagare" 62 500
  × 3 mån (03/05/08). Raderna gör /api/granskning-demo:n realistisk (flaggarna trigas); de gör
  2023/2024-resultaten kraftigt negativa — det är poängen med granskningsvyn.

## Run

```bash
cd /home/claudecode/bostadsratt
python3 -m venv .tmp/venv
.tmp/venv/bin/pip install fastapi uvicorn pytest httpx python-multipart
.tmp/venv/bin/python -m app.main           # serves API + web/ on one port
# → http://127.0.0.1:8651  (env PORT overrides)
.tmp/venv/bin/python -m pytest tests/ -q
```

Hosting-entry (vm106, se `hosting.yaml` rot): `python app/server.py` binder `0.0.0.0:$PORT`
(fallback 8651). DB-fil kan pekas om med env `BOSTADSRATT_DB`.

## Door-gate (säkerhet, MC 12918 — PINNAT)

- env `SYRSAN_DOOR_TOKEN` SATT → `app/door.py`-middleware gate:ar **alla** anrop
  (static SPA-mount + `/api/**` + exporter): cookie `syrsan_door` == token
  (`hmac.compare_digest`, bytes → klarar icke-ASCII) eller svensk lådsida 401
  ("Syrsadmin – åtkomstkrav", fält `password`, knapp "Logga in", relativ
  `action="./door"` → prefix-säker under `/syrsan/`). Fel → 401 + "Felaktigt lösenord";
  rätt → 303 `Location: ./` + `Set-Cookie: syrsan_door=…; HttpOnly; Path=/;
  SameSite=lax` (ingen utgång). `POST */door` är exempt från gate:en. Token alldrig i
  svar eller loggar (ingen query-param-login).
- env UNSET → appen körs i **public-demo-posture** (LAN/lokal utveckling + publikt
  demo-läge): mutations är då världsnåbara, så `app/demo_guard.py` (`DemoWriteGuard`,
  MC 2034.2 public-demo parity) begränsar skrivningar per besökare — token-bucket
  **10 writes/5 min** (`CAPACITY=10`, `WINDOW_SECONDS=300`; burst 10, hinken fylls på
  löpande under fönstret), endast POST/PUT/PATCH/DELETE, GET är undantaget; överskridet
  blir **429 + `Retry-After: 300`** med svensk demo-text. Besöksnyckel:
  `CF-Connecting-IP` → första värdet i `X-Forwarded-For` → `request.client.host`
  (minnet är begränsat via `MAX_TRACKED=5000`). Guarden installeras **endast** medan
  dörren är UNSET (wiring i `app/main.py`); är dörren ARMED sitter mutations bakom
  auth och guarden är **inte** installerad — styrelsens bulk-arbete får inte begränsas.
- `app/server.py`: `PUBLISH_MODE=1` + ingen token → vägrar starta, exit 2, stderr
  (fail-closed; reconcilern sätter PUBLISH_MODE via drop-in env på vm106).
- LIMITATION: en delad engångs-loren, inga användare/sessioner; **rate limit finns
  endast i dörr-löst läge** (DemoWriteGuard ovan) — i armed-läge finns ingen rate
  limit alls, mutations skyddas där enbart av grinden. Publikt läge bakom TLS/reverse
  proxy. Tests: `tests/test_door.py` (mutation-bevisad grind) +
  `tests/test_demo_guard.py` (guard-beteende).

DB file `bostadsratt.db` at repo root, auto-init + auto-seed on first connect.

## Ownership boundary (parallel build, zero shared files)

BACKEND writes ONLY `app/*` + `tests/*`. FRONTEND writes ONLY `web/*`. Neither touches
DESIGN.md, docs/, or the other's tree. FRONTEND codes against THIS endpoint table — never
against the backend source. Integration = run commands above; contract mismatch is a finding.
