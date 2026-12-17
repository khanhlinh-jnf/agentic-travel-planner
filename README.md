# ✈️ Agentic Travel Planner

An AI travel assistant that turns a natural-language request into a reviewable trip plan: flights, accommodation, places, day-by-day itinerary, and a transparent budget.

You stay in control. Compare options, revise a constraint, keep the parts you like, and let the planner refresh only the affected part of the trip.

## Highlights

- Vietnamese conversational trip planning with clarification only when needed.
- Outbound/return flight options, hotel choices per night, and place recommendations with map links when available.
- A detailed VND budget for flights, stays, food, activities, local transport, and contingency.
- Selective replanning: changing hotels does not need to re-search flights.
- A live **Assistant Activity** tab for agent progress, time, LLM tokens, estimated cost, and optional Langfuse traces.

## How it works

```mermaid
flowchart LR
    A[Describe your trip] --> I[Understand requirements]
    I -->|missing details| C[Ask a clarifying question]
    C --> I
    I -->|ready| F[Find flights]
    F --> H[Find stays]
    H --> L[Find places]
    L --> P[Build itinerary and budget]
    P --> R{Review or revise?}
    R -->|Revise| F
    R -->|Approve| DONE[Trip plan]
```

## Data sources

| Need | Preferred source | Safe fallback |
|---|---|---|
| Flights and places | Google Flights / Google Maps via SerpApi MCP | Clearly labelled `mock` data |
| Hotels | Google Hotels via SerpApi MCP | Clearly labelled `mock` data |
| Request understanding and itinerary | GPT-6 Luna (default), GPT-6.1 Terra or Gemini 3.5 Flash Lite | Explicit offline demo mode |

Live and mock evidence are never silently mixed. If a provider fails or a key is missing, the UI marks the fallback source.

Remote MCP attempts time out after 20 seconds. Transport failures and HTTP 500/502/503/504
get one retry; authentication, malformed data, and monthly quota errors do not. A monthly
quota response pauses that provider for 60 seconds in the current process. Changing its
credentials or gateway bypasses the pause. Actual attempts and retries appear in the activity
feed, and cooldown skips do not count as external calls. Google Maps tries an alternate query
for empty or geographic-only results and retains real restaurants when attractions are unavailable.
New hotel searches no longer depend on Booking/RapidAPI. Flights, hotels and places share the
SerpApi quota. Successful hotel searches are cached in memory for five minutes (up to 64 queries),
keyed by the exact destination, dates, guests, price filter and provider credentials. Cache hits
are labelled in the activity feed and retain the original observation time. Errors and mock
results are never cached. Explicit hotel refreshes use the property's own token and bypass caches;
if refresh fails, the previous hotel snapshot is retained with a warning. Old Booking-sourced
trips remain readable. Failed model runs can be retried from their checkpoint using
**Thử lại yêu cầu**, without retyping the request.

## Quick start

### React interface (recommended local experience)

The new React + TypeScript interface includes Discover, a synchronized assistant/itinerary/map
workspace, and browser-saved trips. After the Python dependencies below are installed:

```powershell
cd frontend
npm ci
cd ..
.\.venv\Scripts\python.exe scripts/run_local.py
```

Open <http://127.0.0.1:5173>. This defaults to GPT-6 Luna with simulated travel data.
Add `OPENAI_API_KEYS` to `.env` first. Use `--demo` for an offline demo with no model API
calls, or `--live` to use all configured model/travel provider settings.
See [frontend setup and browser checks](frontend/README.md) for details. The Streamlit client
below remains available.

### 1. Install

```powershell
cd D:\UNI_STUDY\Year3\Semester3\LLMEngineer\Module2\agentic-travel-planner
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

### 2. Choose a mode

**Offline demo — no model or search cost**

```dotenv
USE_MOCK_LLM=true
USE_MOCK_TRAVEL_DATA=true
```

For the React launcher, run `python scripts/run_local.py --demo`.

**Choose a model for each trip**

Set these backend variables privately in `.env`:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=gpt-6-luna
OPENAI_API_KEYS=your-openai-key
GEMINI_API_KEY=your-google-ai-studio-key
USE_MOCK_LLM=false
USE_MOCK_TRAVEL_DATA=true
```

With a ModelAPI.vn key, also set `OPENAI_BASE_URL=https://modelapi.vn/v1` on the backend.
The home page offers GPT-6 Luna (default), GPT-6.1 Terra and Gemini 3.5 Flash Lite.
The API accepts an optional `llm_model` on trip start. Use `gpt-6-luna`, `gpt-6.1-terra`
or `gemini-3.5-flash-lite`. The checkpoint retains the choice across clarification,
revision and retry. A provider error never switches the trip to another model.
`GET /api/capabilities` reports configured models. A key may still be expired or out of quota.

Run the launcher without flags for Luna with simulated travel data, `--gemini` for
Gemini as the initial selection, or `--demo` for offline mode.

**Live travel search — add the search provider keys to `.env` and use `--live`**

```dotenv
LLM_MAX_COMPLETION_TOKENS=3200

USE_MOCK_TRAVEL_DATA=false
SERPAPI_API_KEY=your-serpapi-key
SERPAPI_MCP_URL=https://mcp.serpapi.com/mcp

HOTEL_SEARCH_CACHE_TTL=300
```

Never commit `.env` or API keys. Missing travel providers fall back to labelled mock data.
`BOOKING_MCP_URL` and `RAPIDAPI_KEY` are optional legacy settings for detail lookups on old trips;
they are not needed for new searches. Google Hotels ratings are displayed on their original
five-point scale, while historical Booking ratings keep their ten-point scale.
Live Gemini requires its own key; a missing key is reported explicitly.

### 3. Start backend and frontend

Terminal 1 — FastAPI backend:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — Streamlit frontend:

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Open the app at <http://127.0.0.1:8501>. API documentation is available at <http://127.0.0.1:8000/docs>.

## Notes

- Prices are provider snapshots and may change before checkout.
- This is a planning assistant, not a booking service: it does not pay, sign in, submit booking forms, or hold inventory.
- Travel budget (VND) and LLM operating cost (USD) are intentionally shown separately.
- Langfuse tracing is optional. By default, prompt and output content are not exported (`TELEMETRY_CAPTURE_CONTENT=false`).
- With `DATABASE_URL`, Postgres preserves trip state across backend restarts. Without it,
  the local demo uses memory and browser snapshots become read-only after a restart.

## Deploy a public demo

Use the included [Render Blueprint](render.yaml) for the React static site and one free
FastAPI service, with a Neon Postgres database. Follow the [deployment runbook](docs/DEPLOY_RENDER_NEON.md)
for credentials, public URLs, CORS and verification. The public configuration uses real
OpenAI and Gemini models, live MCP travel data with fallback on provider errors, browser-specific access and durable daily action limits.

Postgres preserves graph interrupts, itineraries, preferences, conversation and run history
across restarts. Locally, no `DATABASE_URL` keeps the existing memory/JSON behavior;
`--demo` explicitly stays offline. Add comma-separated `GEMINI_API_KEYS` for additional
keys; these merge with the existing `GEMINI_API_KEY`, without automatic quota retries.

## Evaluation

See [evaluation runbook](docs/EVALUATION_RUNBOOK.md) for offline regression checks,
versioned baselines and Gemini quality experiments. The [implementation plan](docs/EVALUATION_PLAN.md)
and [50-case review ledger](docs/EVALUATION_DATASET_REVIEW.md) record scope and remaining review.

Cost/caching work: see [runbook](docs/COST_CACHING_RUNBOOK.md) and
[implementation plan](docs/COST_CACHING_PLAN.md). Run the 200-request offline replay:

```powershell
python -m benchmarks.runner --output benchmarks/reports/latest
```

This simulates generation costs and tests output reuse; it makes no model API calls.
Exact/semantic response caches and daily operating budgets remain disabled by default.

Explicit live OpenAI measurement using the configured key:

```powershell
python -m benchmarks.openai_runner --workers 6 --max-usd 5 --output benchmarks/reports/openai_live
```

Live runs record provider usage and include embedding costs; use a fresh output directory each run.

## Built with

`React` · `TypeScript` · `FastAPI` · `LangGraph` · `MCP` · `Gemini` · `OpenAI` · `Streamlit` · `SerpApi (Google Flights, Hotels, Maps)` · `Langfuse`

---

Built as an LLM Engineering capstone focused on transparent, reviewable travel planning rather than autonomous booking.
