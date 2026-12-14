# Render, Neon and Gemini Key Pool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prepare and verify a free Render deployment with durable Neon storage and explicit Gemini key selection.

**Architecture:** A Render static site serves the existing React build; one Render Python web service runs FastAPI/LangGraph and local MCP fixtures. Neon stores graph checkpoints, preferences, trip metadata, conversation and run history. Anonymous visitors keep a private browser token; there is no account synchronization.

**Tech Stack:** React/Vite, FastAPI, LangGraph AsyncPostgresSaver, psycopg pools, Neon, Render Blueprint, Google GenAI.

## Execution ledger

- Ruling: use the official synchronous PostgresSaver through an async thread adapter instead of AsyncPostgresSaver — psycopg rejects Windows Proactor event loops, while MCP subprocesses require them. One bounded connection pool works on both Windows and Linux.
- Durable runtime verified against a dedicated, official PostgreSQL 17 portable instance in ignored `.cache`; no Neon credentials were available. Real application lifecycle tests restore review interrupts, revise, approve, delete, enforce ownership and preserve lookup history.
- Backend suite initially passed 94 tests; 8 browser tests passed. Final review added token non-disclosure and lookup-persistence regressions; both observed failing before fixes.
- A fresh read-only reviewer found exported visitor tokens, missing lookup persistence, invisible delete failures and early deep-link restore. Fixed all four; a browser run now verifies a full API process restart with local trip snapshots removed, cold-start deep links, restored conversation, revision, desktop/mobile, deletion failure and retry.
- Visitor tokens are hashed before persistence/telemetry; exported owner IDs cannot be replayed as UUID bearer tokens.
- Render Blueprint passed the official JSON Schema. React production build passed. Final checks and provider access are recorded in the handoff.
- External access: GitHub CLI is authenticated. User has a GitHub repo and Render account, but no Neon database yet. Neon/Render plugin connections or API tokens have not been confirmed. No public deployment has been claimed.
- Concurrent workspace work: an external commit `5edfc03` appeared on `main`, and city/date-parser changes appeared in `app/services/llm.py` and two existing tests. Preserve those changes; do not attribute them to this deployment task or overwrite them. The only change to their semantic-cache test is formatting an overlong line for Ruff.

**Spec:** User-authorized deployment work in this conversation; existing UI/backend contracts in `docs/FRONTEND_REDESIGN.md`.

## Global Constraints

- Preserve local launch, offline tests, Streamlit and the working React workflow.
- No secret values in source, logs, browser bundles or deployment manifests.
- Hosting uses free tiers; deployment keeps travel providers explicitly simulated.
- Gemini remains the default; no automatic OpenAI fallback.
- Rotate configured keys between calls, do not retry a quota rejection across all keys. Keys in one Google project share quotas.
- No deployment claims without checking the deployed URL; absent provider access is a concrete blocker, not a successful deployment.

## Review Focus

- Process restart during plan review: restore the same thread and resume the interrupt.
- Another visitor with a known thread ID: deny reads, edits and lookups.
- Concurrent generation and exhausted daily allowance: reject early, without an LLM call.
- Render cold start or unavailable backend: show connection progress and retry safely without replaying trip mutations.
- Quota/key failures and duplicate configuration: bounded one-call behavior, cooldown, deduplication, no secret disclosure.

### Task 1: Durable runtime and visitor boundaries

**Files:** `app/services/database.py`, `app/memory/store.py`, `app/graph.py`, `app/api.py`, `app/main.py`, `app/config.py`, `tests/test_deployment_runtime.py`.

**Interfaces:** Database lifecycle supplies an async saver and query pool; sync preference methods retain their interface. Trip endpoints retain current response fields and add persisted conversation; a catalog lists only the current visitor's trips.

- [x] Add postgres dependencies and explicit database/public settings.
- [x] Write regression checks for ownership and lifecycle; verify the uncovered behavior.
- [x] Initialize schema and checkpointer in FastAPI lifespan, fail explicitly when required persistence is unavailable.
- [x] Store preferences, catalog, conversation and run history in Postgres.
- [x] Add catalog/deletion and owner checks; bound anonymous public mutations with persisted daily counts and concurrency admission.
- [x] Verify checkpoint restore across independent app lifecycles against Postgres when available.

### Task 2: Gemini key pool

**Files:** `app/services/gemini_keys.py`, `app/services/llm.py`, `app/services/model_pipeline.py`, `scripts/run_local.py`, `.env.example`, `tests/test_gemini_keys.py`.

**Interfaces:** `configured_keys(config)` merges legacy and plural settings; a locked pool selects one healthy key for each call. Provider errors keep current HTTP behavior.

- [x] Prove deduplication, rotation, cooldown and no repeated calls on 429 with fake clients.
- [x] Implement lazy clients per key and safe shutdown.
- [x] Keep singular key configuration working and update capability/launcher checks.

### Task 3: Deployment frontend behavior

**Files:** `frontend/src/lib/api.ts`, `frontend/src/lib/usePlanner.ts`, `frontend/src/lib/useBackend.ts`, `frontend/src/App.tsx`, frontend styles/tests.

**Interfaces:** API calls attach the existing visitor token; health checks use bounded retries and cancellation. Mutating SSE requests are sent once after readiness.

- [x] Add backend wake progress, offline/retry states and persisted catalog reconciliation.
- [x] Retain browser snapshots when offline; restore editing from Postgres after backend restart.
- [x] Update persistence descriptions to reflect actual server capabilities.
- [x] Verify desktop/mobile connection states and existing core flows using Playwright.

### Task 4: Render packaging and final verification

**Files:** `render.yaml`, `requirements-runtime.txt`, `requirements.txt`, `.python-version`, `docs/DEPLOY_RENDER_NEON.md`, README, deployment verification script.

- [x] Configure static build, Python service, health check, public origins and production settings without embedded secrets.
- [x] Validate Blueprint schema and install/build commands; keep runtime dependencies minimal.
- [x] Run backend checks, React build and browser workflows.
- [ ] Provide exact Neon setup and Render environment instructions; deploy only through confirmed provider access.
- [ ] Verify real database restart behavior and public URLs if credentials/connections are available; report any remaining access requirement accurately.
