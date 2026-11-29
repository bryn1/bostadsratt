# BRF Syrsan admin

En administrerings- och analysapp för en svensk bostadsrättsförening (demo-föreningen
"BRF Syrsan i Helsingborg"): lägenheter, medlemmar och rättigheter, bokföring av
transaktioner (enskilda + bulk-avgiftsbokning), nyckeltal och avgiftskalkyl med
räntesensitivitet och 5-årsprognos, årsredovisning (resultat- och balansräkning,
redigerbar förvaltningsberättelse, årjämförelse, export), CSV-import, boksluts-JSON —
och **Granskning**: en read-only investerings- och kostnadsskalighetsanalys som flaggar
mönster i föreningens utflöden (belopp utan referens, jämnt rundade belopp, utbetalningar
i slutet av december, kategori-koncentration, återkommande "engångsposter") mot riktmärken
i kr/m². Backend: FastAPI + SQLite (stdlib `sqlite3`). Frontend: vanilla ES-modul-SPA,
serverad på samma port. Ingen build-step, ingen Node.

## Köra

```bash
cd /home/claudecode/bostadsratt
python3 -m venv .tmp/venv
.tmp/venv/bin/pip install fastapi uvicorn pytest httpx python-multipart
.tmp/venv/bin/python -m app.main    # API + webb-SPA på samma port (default 8651, env PORT)
# → http://127.0.0.1:8651
.tmp/venv/bin/python -m pytest tests/ -q
```

Hosting-entry: `python app/server.py` binder `0.0.0.0:$PORT` (se `hosting.yaml`).
DB-filen `bostadsratt.db` skapas och sådds automatiskt vid första anropet; env
`BOSTADSRATT_DB` pekar ut en annan fil.

## LIMITATIONER (viktigt — läs innan du delar)

- **Access: door-gate (MC 12918).** Är env `SYRSAN_DOOR_TOKEN` **SATT** krävs cookie
  `syrsan_door` == token på *alla* anrop (SPA + `/api/**` + exporter); utan cookie
  serveras en svensk lådsida ("Syrsadmin – åtkomstkrav") där man loggar in med
  lösenordet (POST `./door`, relativ → fungerar under prefix som `/syrsan/`); fel
  lösenord → "Felaktigt lösenord". Korrekt → 303 + cookie HttpOnly, SameSite=Lax,
  Path=/, utan utgång. Token förekommer aldrig i svar eller loggar. Är env **UNSET**
  är appen öppen men körs i **public-demo-posture**: `app/demo_guard.py` begränsar
  då mutationer (POST/PUT/PATCH/DELETE) per besökare med en token-bucket på
  **10 writes/5 min** (GET är opåverkat; överskridet → 429 + `Retry-After: 300` med
  svensk demo-text). Är dörren ARMED installeras inte guarden — mutations skyddas
  av inloggningen i stället. I publicerings-
  läge (`PUBLISH_MODE=1`, sätts av reconcilern) vägrar `app/server.py` att starta utan
  token (fail-closed). **LIMITATION: en delad engångs-loren är en dörr, inte en
  inloggning**: inga användare, inga sessioner; rate limit finns **endast** i
  dörr-löst läge (demo-garden ovan), inte i armed-läge — publikt läge bör
  ligga bakom TLS/reverse proxy.
- **LIMITATION: all data är fabricerad demo.** Allt som sådds (enheter, medlemmar,
  transaktioner, bokslut, föreningens organisationsnummer) är påhittad demo-data med
  " (demo)"-suffix/`demo:true` — det finns inga verkliga personuppgifter i repo:t.
- Granskningsanmärkningarna är **mönsterflaggor, inte anklagelser**: systemet har inget
  leverantörsfält och inga fakturakopior, så varje flagg måste kontrolleras mot
  fakturaunderlaget.

Mer: `docs/ARCHITECTURE.md` (pinnat API-/domänkontrakt) och `DESIGN.md` (designtokens).
