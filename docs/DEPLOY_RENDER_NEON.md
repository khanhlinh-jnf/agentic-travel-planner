# Deploy React + FastAPI on Render with Neon

The repository includes `render.yaml`: a free static site and one free Python web service.
No Render database, paid disk, worker or scheduled keep-alive is created. The service uses
OpenAI, Gemini and live MCP travel providers, with clearly labelled fallback on provider errors.

## 1. Neon database

Create a **Free** Neon project, preferably near Render's Singapore region. Create a dedicated
database for this application and copy its Postgres connection URI from **Connect**. Retain
`sslmode=require` (and any other supplied SSL options). Both direct and pooled URIs are
supported; prepared statements are disabled. Do not paste the URI into a chat, Git commit,
frontend variable, screenshot or issue.

For local verification, add it privately to the repository `.env`:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require
```

The API initializes its own schema and official LangGraph checkpoint tables at startup.
There is no destructive automatic reset. If the configured database is unavailable,
startup fails clearly instead of switching to volatile memory.

## 2. Model credentials

Set `OPENAI_API_KEYS` on the API service for GPT-6 Luna (default) and GPT-6.1 Terra.
The server uses the first key. Verify access with a short trip request for each model.
The model list only checks whether credentials are present.
For ModelAPI.vn-issued keys set `OPENAI_BASE_URL=https://modelapi.vn/v1` in the backend
environment before the first deploy. Leave it unset for direct OpenAI keys. Requests
including trip details go to the selected gateway. Reseller prices stay unknown unless
you configure `LLM_PRICES_JSON` with rates for your account.

### Gemini keys

Keep the current `GEMINI_API_KEY` and add the other keys privately:

```dotenv
GEMINI_API_KEYS=SECOND_KEY,THIRD_KEY
```

The application merges the comma-separated list with the legacy singular key, removes
duplicates, and rotates selection between model calls. Clients are created lazily and reused.
On quota failure the selected key cools down; the failed call is **not** retried across every
key. Authentication failures cool down that key for longer. There is no OpenAI fallback.
Keys belonging to the same Google project share project quotas; extra keys do not multiply
that project's allowance. See [Google rate limits](https://aistudio.google.com/docs/rate-limits).

On Render, use **one** `GEMINI_API_KEYS` value containing all keys, including the original.
`GEMINI_API_KEY` is optional there. Keys stay on the API service.

## 3. Render Blueprint

Push the reviewed changes to your GitHub repository. In Render, choose **New > Blueprint**,
connect the repository and select the branch containing `render.yaml`.

Confirm the API instance is **Free**, and the frontend is a **Static Site**. Supply:

| API environment variable | Value |
| --- | --- |
| `DATABASE_URL` | Neon connection URI with SSL |
| `OPENAI_API_KEYS` | OpenAI project key for Luna and Terra |
| `GEMINI_API_KEYS` | All Gemini keys, comma-separated |
| `SERPAPI_API_KEY` | SerpApi MCP credential shared by Google Flights, Google Hotels and Google Maps |
| `CORS_ORIGINS` | Exact frontend origin, e.g. `https://agentic-travel-ui.onrender.com`; no trailing slash |

The static site also prompts for `VITE_API_BASE_URL`: enter the API's public HTTPS origin,
e.g. `https://agentic-travel-api.onrender.com`. This is a public URL, not an API key.
Blueprints cannot chain a service env reference through another referenced env variable;
the public API URL is supplied explicitly instead.

During initial creation, the example origins above may be used as placeholders. Render
chooses actual subdomains, which can differ if a name is unavailable. After creation:

1. Copy the API's actual HTTPS origin into the static site's `VITE_API_BASE_URL`, then
   **Save, rebuild, and deploy** the static site. Vite embeds this value at build time.
2. Copy the static site's actual HTTPS origin into API `CORS_ORIGINS` and redeploy the API.
3. Use origins without trailing slashes. CORS accepts comma-separated origins if you add a
   custom domain later.

You can also create the API as a Web Service and the frontend as a Static Site manually.
A Blueprint automates those same resource definitions; a Render Project groups resources.

Other settings are supplied by the Blueprint:

- Python 3.12 and Node 22 version files; runtime-only API dependencies.
- Bind to `0.0.0.0:$PORT`, one worker, `/health` health check.
- Required Postgres persistence and anonymous visitor isolation.
- One concurrent mutation, six mutations per minute, 60 per database UTC day.
- POST actions include starts, revisions, approvals and provider lookups. They consume a
  reservation before executing; reads/deletion do not consume model-action allowance.
- GPT-6 Luna, GPT-6.1 Terra and Gemini 3.5 Flash Lite, live MCP travel search with error fallback, no cache embeddings or other optional paid integrations.

## 4. Check the deployment

```powershell
.\.venv\Scripts\python.exe scripts/check_deployment.py --api-url https://YOUR-API.onrender.com --ui-url https://YOUR-UI.onrender.com
```

This makes only readiness/CORS requests, no model calls. Expected capabilities:
`llm_provider=openai`, `llm_model=gpt-6-luna`, `llm_mode=live`, `trip_persistence=postgres`, `travel_data_mode=live_with_fallback`.

Then make one trip in the browser, wait for plan review, and redeploy/restart the API. Reopen
the same browser: the trip, conversation, budget, run history and review interrupt should
remain available. Revise one constraint, then approve. Verify a separate browser cannot read
the thread. Do not expose visitor tokens: they grant access to that browser's plans.

## Behavior and limits

- Render Free sleeps after inactivity. The static homepage remains available; the UI polls
  readiness for up to two minutes and labels connection state. It never automatically replays
  a trip POST. See [Render Free limits](https://render.com/docs/free).
- Trips and preferences are durable on Postgres. Browser snapshots still support offline
  viewing; the list shows the most recent 12 trips. A private visitor token lives in this
  browser. Clearing browser storage loses that token; account login and cross-device recovery
  are not implemented. Saved trips from older local origins are not automatically migrated.
- LLM usage is recorded from actual provider responses, including thinking tokens. Daily
  action admission is durable and atomic. It limits calls rather than enforcing a dollar cap.
  Hosting free tiers do not imply unlimited Gemini usage or free travel APIs.
- This is one public demo instance, not a multi-worker service. Scaling requires distributed
  execution locks/admission; keep `--workers 1` and one Render instance.
- Trace/plan data can contain a user's entered travel details. Delete a trip to remove its
  session and checkpoint data; reusable preferences remain attached to the visitor token.

## Verification for maintainers

Use a dedicated test database, never a production Neon database:

```powershell
$env:TEST_DATABASE_URL='postgresql://TEST_USER:TEST_PASSWORD@localhost:5432/travel_test'
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm ci
npm run build
npm test
```

Integration tests create synthetic trips and reset the test database's daily counter. The
GitHub `Deployment checks` workflow supplies an isolated PostgreSQL 17 service and runs the
backend suite plus browser checks without Gemini credentials or live travel API calls.

Local Gemini uses `.\.venv\Scripts\python.exe scripts/run_local.py --gemini`. With `DATABASE_URL`,
it uses Postgres. `--demo` explicitly disables remote database persistence and all model calls.
