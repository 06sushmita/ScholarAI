# Maharashtra Scholarship Eligibility Assistant — PRD

## Original problem statement
New project built strictly phase by phase (Phase 0–8), one phase at a time. Each phase gets full testing (unit, integration, API, frontend, security, regression), a completion report, and explicit user approval before the next phase starts.
Phases: 0 Init/Env; 1 DB, Auth, Student Profiles; 2 MahaDBT 2.0 scheme discovery via each scheme's "Details" page (NEVER GRs, no GR fallback, record failures honestly, keep the Details URL); 3 Details content + PDF text extraction (PyMuPDF, no OCR); 4 LLM rule extraction (backend/llm.py only, Universal Key via emergentintegrations); 5 Seven verification gates, validation, admin approval; 6 Deterministic eligibility engine; 7 Student/Admin dashboards; 8 System testing & deployment readiness.
Rules: no vector DBs, no OCR, no fabricated data, the LLM never decides eligibility, admin approval before rules go active, source evidence + rule version history, respect site restrictions, protect student data, label Live / Manually verified / Sample data.

## User choices
- Sign-in (Phase 1): Emergent-managed Google Sign-In + Email/Password (Emergent-managed auth instead of custom JWT)
- Admin emails: mishrasushmita06@gmail.com, siddhichavan52@gmail.com

## Architecture
- Backend /app/backend: server.py → main.create_app (lifespan, CORS, request-id + JSON logging, error handlers); config.py (validated Settings); database.py (Database class, INDEXES registry); llm.py (sole LLM module, claude-sonnet-5-5 by default, timeouts, JSON validation, single-flight 5-min cached live check); routes/health.py; schemas/; models/base.py; services/mahadbt_recon.py; utils/{errors,logging,source_policy}.py; tests/ (80 pytest).
- Frontend /app/frontend/src (CRA): pages Landing, SystemStatus, SourcePolicy, NotFound; MainLayout; components layout/states/common/landing/status; services apiClient/healthService; hooks useServiceHealth.
- Docs: README.md, docs/MAHADBT_RECON.md, test-reports/phase0/.

## Implemented
- 2026-12-06: Requirements acknowledged.
- 2026-12-06: Phase 0 complete. Health endpoints, config validation, DB/LLM modules, logging, errors, landing/status/policy UI, recon probe + docs. Backend pytest 80/80 passed. The testing agent reported 13 findings; 4 fixed (concurrent live LLM calls, stale healthy display, diagnostics re-triggering live checks, frontend timeout for live checks).
- 2026-12-06: NEW PHASE 1 complete (awaiting approval). Emergent-managed Clerk auth (Google + email/password) with student/admin roles stored in `users` (ADMIN_EMAIL allowlist); 10 collections with $jsonSchema validators + indexes (db_schema.py); student profiles (optional fields = unknown); MahaDBT 2.0 Details-only discovery (services/mahadbt: polite fetcher with robots-first, manual redirect checks, GR block, retries, 429 stop; listing/Details parsers; versioned content; document metadata registration); public scheme APIs; admin monitor/logs/status/retry/review/audit; users/roles page; frontend screens. Backend pytest 143/143. The real portal is unreachable (robots ConnectTimeout) and the honest failure is recorded.
- 2026-12-06: NEW PHASE 2 complete (awaiting approval). services/processing (content.py: Details section grouping + quality checks, PyMuPDF page-wise PDF extraction, scanned -> requires_manual_review, corrupted -> failed; pipeline.py: runs, PDF download via polite fetcher (GR blocked), two-pass extraction, deterministic post-validation: verbatim quote check, operator wording/direction, threshold must appear in quote, annual-period wording, unverified candidate citation, nothing dropped). llm.py: extract_candidate_conditions + verify_and_draft_rules with JSON validation/retries/usage meta. 5 new collections (processed_content, document_pages, candidate_conditions, unmapped_conditions, extraction_runs); drafts in scholarship_rules status=draft. 8 admin APIs (routes/admin_processing.py). UI: /admin/processing + /admin/processing/:schemeId (tabs content/documents+pages/candidates/drafts/unresolved). Backend pytest 173/173. Testing agent iteration_3: 37 findings; fixed 051, 052, 072, 073.

## Recon key finding
mahadbt2.maharashtra.gov.in is unreachable from this environment (ConnectTimeout). Secondary sources say the Details button may be behind login. Must be resolved before Phase 2.

## Revised roadmap (2026-12-06, user-approved consolidation)
- Phase 0 – DONE (unchanged)
- New Phase 1 = old 1 (DB, auth, student profiles) + old 2 (MahaDBT 2.0 Details discovery/extraction)
- New Phase 2 = old 3 (Details content + PyMuPDF text) + old 4 (LLM rule extraction)
- New Phase 3 = old 5 (7 verification gates, validation, admin approval) + old 6 (deterministic TRUE/FALSE/UNKNOWN engine)
- New Phase 4 = old 7 (student/admin dashboards) + old 8 (system testing, deployment readiness)
- Only the phase the user explicitly authorizes is implemented; awaiting the new Phase 1 prompt.

## Backlog
- Phase 2 open review items (iteration_3): drafts may use an older processed version or historical/unlinked documents (050, 057); short PDF pages (<20 chars) excluded (053); PDFs on other gov hosts blocked by allowlist (054); draft not flagged incomplete when PDFs failed/scanned (058); malformed AI entries dropped instead of retried (059, 075); operator/value/data_type schema not enforced (060); busy guard per run type / non-atomic / not cleared on DB failure (061-063); Retry failed doesn't retry AI extraction or partial docs (064, 083); run errors not shown in UI (056, 066); stale unresolved items not reconciled (080); evidence cards lack passage context and page version (077, 079, 085); missing indexes (068-071, 082); no queue filters (086).
- Phase 1 open review items (iteration_2): schemes listed without a Details control are not recorded; /school-student not in MAHADBT_LISTING_PATHS; a listing with 0 parsed entries still marks the run completed; department heuristic may pick a page heading; admins can promote any user (not limited to ADMIN_EMAIL); removing an email from ADMIN_EMAIL does not revoke; attempt counter double-increments; signed-out JWT valid until expiry (~60s); duplicate inline text in parser; plus smaller UI/perf items.
- Phase 0 open review items: recon probe should stop on robots failure/429 and record redirects; README per-app .env steps; summary should include AI status; failed live checks cached 5 min; no frontend unit test files; CORS headers on unhandled 500s; LLM live endpoint has no rate limit.
- P0: Phase 1 on approval → Phase 8.
