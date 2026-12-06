# Maharashtra Scholarship Eligibility Assistant — PRD

## Original problem statement
New project built strictly phase-by-phase (Phase 0–8), one phase at a time, with full testing, regression and a completion report after each phase, and explicit user approval before the next phase.
Phases: 0 Init/Env; 1 DB, Auth, Student Profiles; 2 MahaDBT 2.0 Scheme Discovery via "Details" pages (NEVER GRs, no GR fallback, record failures honestly, keep Details URL); 3 Details content + PDF text extraction (PyMuPDF, no OCR); 4 LLM rule extraction (backend/llm.py only, Universal Key via emergentintegrations); 5 Seven verification gates, validation, admin approval; 6 Deterministic eligibility engine; 7 Student/Admin dashboards; 8 System testing & deployment readiness.
Rules: no vector DBs, no OCR, no fabricated data, LLM never decides eligibility, admin approval before rules go active, source evidence + rule version history, respect site restrictions, protect student data.

## User choices
- Sign-in: Emergent-managed Google Sign-In + Email/Password (via Emergent-managed auth, replaces custom JWT)
- Admin emails: mishrasushmita06@gmail.com, siddhichavan52@gmail.com

## Status
- 2026-12-06: Requirements acknowledged. No implementation yet. Waiting for Phase 0 prompt.

## Backlog
- P0: Phase 0 → Phase 8 in order, each on user approval.
