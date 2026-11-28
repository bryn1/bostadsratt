# PLACEMENT — BRF Syrsan admin (layout-v2, MC 3693)

Repo root: `/home/claudecode/bostadsratt` (git tree at root).
Why here: the session workspace holds this project AND its audit trail; the run's DoD check
reads `/home/claudecode/bostadsratt/.audits/202611281710-f7140ca1/out/`. Per layout v2 one
dir per project with `docs/ARCHITECTURE.md` + `.audits/` run dirs + `.tmp/` scratch INSIDE it.
No sibling dirs (`bostadsratt-audit-*`, `<seat>-bostadsratt-*`) are created — banned by the
convention; the run dir already lives under `.audits/`.

## File tree (target state after this contract is built)

```
/home/claudecode/bostadsratt/
├── DESIGN.md                      # NEW this run — design tokens + direction
├── docs/
│   └── ARCHITECTURE.md            # NEW this run — pinned contract (the Architect keeps true)
├── .audits/
│   └── 202611281710-f7140ca1/
│       └── out/
│           ├── REQUIREMENTS.md    # existing (input)
│           └── PLACEMENT.md       # NEW this run (this file)
├── .tmp/                          # scratch + isolated venv (.tmp/venv), gitignored
├── app/                           # backend modules (one concern per file)
│   ├── main.py  db.py  domain.py
│   ├── r_units.py  r_members.py  r_tx.py  r_kalkyl.py
│   ├── r_redovisning.py  r_import.py
├── web/                           # static frontend served by app.main
│   ├── index.html
│   ├── css/tokens.css  css/app.css
│   └── js/api.js  js/router.js  js/views/*.js
├── tests/                         # pytest contract tests
│   └── test_api.py  test_kalkyl.py
├── bostadsratt.db                 # SQLite DB file (auto-seeded; gitignored)
└── .gitignore                     # .tmp/, __pycache__/, *.db, *.db-wal
```

No other directories. Application code is written by the builder children per
docs/ARCHITECTURE.md — this run writes only the three docs listed as NEW above.
