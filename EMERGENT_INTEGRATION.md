# Emergent Overlay Integration Guide

Extract this zip directly into the project root (/app) so files overwrite matching paths under ackend/ and rontend/src/.

## Why this is drop-in safe
- Zero changes to package.json, 
equirements.txt, .env, or db_schema.py validators.
- Preserves all existing Clerk auth, MongoDB collections, and MahaDBT endpoints.
- USE_INMEMORY_DB is off by default; MongoDB is used automatically.
- emergentintegrations and Clerk work normally when configured in .env.

## After extracting in Emergent
1. Restart backend & frontend services (sudo supervisorctl restart backend frontend or equivalent).
2. Verify build/tests: pytest backend/tests/test_end_to_end_flows.py.
