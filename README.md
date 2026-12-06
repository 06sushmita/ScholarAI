# Maharashtra Scholarship Eligibility Assistant

Helps students find Maharashtra government scholarship schemes they may qualify for.
Scheme information comes **only** from each scheme's **"Details"** page on the official **MahaDBT 2.0** portal (never from GRs).
An LLM extracts eligibility conditions, an administrator approves them, and eligibility is calculated by **deterministic backend rules**.

## Objectives
- Collect scheme data from MahaDBT 2.0 Details pages, keeping source URL, quotations, headings and page numbers.
- Extract draft rules with an LLM (extraction only), verify them through validation gates, and require admin approval.
- Calculate eligibility deterministically. Keep source evidence and rule version history.
- Label data as **Live**, **Manually verified** or **Sample development data**.

## Development phases
0 Setup (current) · 1 DB, auth, profiles · 2 MahaDBT 2.0 Details discovery · 3 Content & PDF text (PyMuPDF, no OCR) · 4 LLM rule extraction · 5 Seven verification gates & approval · 6 Eligibility engine · 7 Dashboards · 8 System testing.

## Technology stack
| Layer | Choice |
|---|---|
| Frontend | React 19 (CRA + CRACO), React Router 7, TanStack Query, Tailwind, shadcn/ui |
| Backend | Python 3.11, FastAPI, Motor (async MongoDB) |
| Database | MongoDB |
| LLM | `emergentintegrations` with the Universal LLM Key (all calls in `backend/llm.py`) |
| PDF | PyMuPDF 2.2 (installed and verified to import; used from Phase 3) |
| Auth | Planned for Phase 1 (student/admin roles) |

## Folder structure
```
/app
├── backend/
│   ├── server.py          # supervisor entry (uvicorn server:app) -> imports main.app
│   ├── main.py            # app factory: lifespan, CORS, middleware, routers, error handlers
│   ├── config.py          # env loading + validation (Settings, ConfigError)
│   ├── database.py        # Database class: connect, ping, index registry, close
│   ├── llm.py             # the ONLY LLM module: timeouts, errors, JSON validation, cached live check
│   ├── routes/health.py   # /api/health, /api/health/database, /api/health/llm
│   ├── schemas/health.py  # response models
│   ├── models/base.py     # BaseDocument / PyObjectId (Mongo _id <-> id)
│   ├── services/mahadbt_recon.py  # polite reachability probe (no extraction)
│   ├── utils/             # errors.py, logging.py (JSON logs, redaction), source_policy.py (GR guard)
│   ├── scripts/run_recon.py
│   └── tests/             # unit, integration, API, security
├── frontend/src/
│   ├── App.js / index.js  # CRA entry points (equivalent of App.jsx / main.jsx)
│   ├── pages/             # LandingPage, SystemStatusPage, SourcePolicyPage, NotFoundPage
│   ├── layouts/MainLayout.jsx
│   ├── components/        # layout/, states/, common/, landing/, status/, ui/ (shadcn)
│   ├── services/          # apiClient.js, healthService.js
│   ├── hooks/useServiceHealth.js
│   ├── utils/format.js
│   └── constants/testIds/
├── docs/MAHADBT_RECON.md
├── test-reports/phase0/
├── .env.example
└── README.md
```

## Installation
```bash
cd backend && pip install -r requirements.txt
cd frontend && yarn install        # use yarn, not npm
```

## Environment variables
Copy `.env.example`. Real `.env` files are git-ignored.

| Variable | Where | Required | Purpose |
|---|---|---|---|
| `MONGO_URL` | backend | yes | MongoDB connection string |
| `DB_NAME` | backend | yes | Database name |
| `CORS_ORIGINS` | backend | yes | Comma-separated allowed origins (credentials are disabled if `*`) |
| `EMERGENT_LLM_KEY` | backend | for LLM | Universal LLM key. If missing, `/api/health/llm` returns `not_configured` (503) |
| `LLM_PROVIDER` / `LLM_MODEL` | backend | no | Default `anthropic` / `claude-sonnet-5-5` |
| `LLM_TIMEOUT_SECONDS` | backend | no | Default 60 |
| `DB_TIMEOUT_MS` | backend | no | Default 3000 |
| `LOG_LEVEL` | backend | no | DEBUG / INFO / WARNING / ERROR |
| `REACT_APP_BACKEND_URL` | frontend | yes | Backend base URL (`/api` is appended) |

## Running
- Backend: `cd backend && uvicorn server:app --host 0.0.0.0 --port 8001` (on Emergent it runs under supervisor: `sudo supervisorctl restart backend`).
- Frontend: `cd frontend && yarn start` (port 3000).

## Database setup
Start MongoDB and set `MONGO_URL` / `DB_NAME`. The app pings MongoDB on startup. If it is down, the app still starts and `/api/health/database` returns `unavailable` (503). Indexes are registered in `database.INDEXES` and created on startup.

## LLM configuration
Set `EMERGENT_LLM_KEY`. `GET /api/health/llm` only checks configuration and makes no LLM call. `GET /api/health/llm?live=true` makes one minimal real call, cached for 5 minutes. Keys are never sent to the frontend.

## Health endpoints
| Endpoint | 200 | 503 |
|---|---|---|
| `GET /api/health` | `status: ok`, version, uptime | — |
| `GET /api/health/database` | `connected`, latency | `unavailable` |
| `GET /api/health/llm[?live=true]` | `configured` / `operational` | `not_configured` / `error` |

Errors use one shape: `{"error": {"code", "message", "request_id"}}`. Every response carries `X-Request-ID`.

## Testing
```bash
cd backend && python -m pytest                # unit + integration + API + security (includes 1 live LLM call)
cd backend && python -m pytest -m "not live"  # skip the real LLM call
cd backend && python -m scripts.run_recon     # MahaDBT 2.0 reachability probe -> test-reports/phase0/
```
Reports are saved in `test-reports/phase0/`.

## MahaDBT 2.0 reconnaissance
See `docs/MAHADBT_RECON.md`. Summary: the portal is `mahadbt2.maharashtra.gov.in`. It is **unreachable from the current hosting environment** (connection timeouts), and secondary sources indicate Details may require login. Both must be resolved before Phase 2.

## Phase 3: rule verification and eligibility engine
- AI drafts are imported per scheme into `eligibility_rules` and run through 7 gates (`services/verification/gates.py`): source, exact quotation, scheme association, section/page, condition & numbers, consistency/conflicts, admin approval.
- Only `ACTIVE` rules approved by an admin are evaluated by the deterministic engine (`services/eligibility/engine.py`); the LLM is never involved.
- Changed Details content pauses affected rules (scheme shows `UNDER_REVIEW`) and creates re-verification versions; history is never overwritten.
- Admin UI: `/admin/rules`, `/admin/rules/:id`, `/admin/eligibility`.
- SAMPLE data for development: `cd backend && python -m scripts.phase3_sample_data` (labelled `[SAMPLE]`, `*.invalid` URLs).
- Tests: `cd backend && python -m pytest -q` (conftest raises the local dev mongod open-files limit automatically).
