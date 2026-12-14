# Agentic Travel — React UI

React + TypeScript + Vite client of the existing FastAPI/LangGraph/MCP application. The original `ui/streamlit_app.py` remains usable.

## Illustrated guide and documentation

Open `/#/guide` for the walkthrough and `/#/docs` for the architecture and revision examples.
The guide uses screenshots of one isolated four-day trip. To refresh them, start the
demo from the repository root and use another terminal for the capture command.

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py --demo --api-port 8003 --ui-port 5176
node frontend/scripts/capture-guide.cjs
```

The capture script uses Chrome, checks the backend mode before submitting data,
verifies the flight change and writes JPEGs to `frontend/public/guide`. Keep the dates,
dimensions and comparison figures in `Guide.tsx` in sync with the captured trip.

## Local launch

Requirements: Python 3.11+ with the repo's requirements installed and Node.js 22 LTS. Install the locked frontend dependencies:

```powershell
cd frontend
npm ci
cd ..
.\.venv\Scripts\python.exe scripts/run_local.py
```

Open **http://127.0.0.1:5173**. The launcher starts both services and defaults to real Gemini with explicitly labelled mock travel providers. Add `GEMINI_API_KEY` to the repository `.env` first. It does not edit `.env`. Stop both services with Ctrl+C. Use `--demo` for an offline demo with no model API calls.

For real Gemini with simulated flights, hotels and places, add `GEMINI_API_KEY` to the
repository `.env` and run:

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py
```

No mode flag is needed; `--gemini` remains a compatible alias. The default model is
`gemini-3.5-flash-lite`; `LLM_MODEL=gemini-...` in `.env` can override it.
This mode uses Gemini API tokens. It never uses the OpenAI key. The home page displays the
actual provider/model; `/api/capabilities` also reports whether model and travel data are live.
Google quota and missing-key failures are surfaced to the user.

Use all configured provider/model and travel settings in `.env`:

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py --live
```

This mode can make paid API calls according to the existing backend configuration. API keys stay on the backend; never add them to `VITE_*` variables.

For separate terminals, run the existing API script and `scripts/run_frontend.ps1`. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`; set the shell environment variable `TRAVEL_API_URL` before launching Vite to change this target. `VITE_API_BASE_URL` is only needed when deliberately bypassing this local proxy.

```powershell
# Choose alternate ports if the defaults are occupied.
.\.venv\Scripts\python.exe scripts/run_local.py --api-port 8001 --ui-port 5175
```

The launcher checks both ports before starting either service and prints the app URL only
after the API and React respond. If a port is occupied, stop the earlier terminal with
Ctrl+C or choose alternate ports. The launcher never stops an unrelated server for you.

## Experience

- Discover with locally bundled destination photographs/fonts, natural-language input and optional preferences.
- Assistant/itinerary/map workspace: actual SSE task events, clarification, selective revision, per-night hotel selection, flight options, provider lookups and approval confirmation.
- Accessible day tabs, individual activity/day revision requests, reorder requests, full-trip table and JSON export. Changes are only displayed after a real backend response.
- Budget preview from actual selected prices. Approved totals come from the backend.
- Resizable/collapsible outer panels on desktop; focused assistant/itinerary/map tabs below 1200px.
- Saved trip snapshots and conversation history in this browser (up to 12), with backend reconciliation on reopening. With Postgres configured, plans and review interrupts remain editable after a backend restart; without it, snapshots become read-only.

## Map and persistence boundaries

Leaflet uses OpenStreetMap tiles and Photon geocoding of actual named places. External map services require internet access, can reject requests or fail to resolve names, and are not required for the planning workflow. Unresolved/generic places receive no invented pins. Locations are approximate and should be checked against provider links. There is no route optimization or booking/payment implementation.

Browser storage provides offline snapshots. When `DATABASE_URL` is configured, Postgres also stores checkpoints, preferences, conversation and run history; the trip list reconciles with that browser's server catalog. A private browser token grants access, with only its hash stored as the server owner ID. Clearing browser data loses that token; account login and cross-device recovery are not implemented. See [Render + Neon deployment](../docs/DEPLOY_RENDER_NEON.md).

## Checks

```powershell
npm run build
npm test
```

Browser tests use a separate FastAPI process on **8002** and Vite on **5174** with offline model and travel flags, so they do not consume model/search credits. They exercise the real API, SSE and local MCP workflow. Chrome must be installed (default Playwright channel `chrome`); set `PLAYWRIGHT_CHANNEL=msedge` to use Edge. Linux/CI can use `npx playwright install chromium` and set `PLAYWRIGHT_CHANNEL=chromium`.

Screenshots are written to `../.cache/ui-review/` at desktop, tablet and mobile widths. The suite includes axe accessibility checks, keyboard/reduced-motion checks, selective replanning, option lookups, approval, restoration and expired backend threads. Browser artifacts are gitignored.

## Structure

```text
src/
  components/   shared controls, dialogs, assistant activity, itinerary, options, budget, map
  lib/          typed API/SSE transport, planner state, browser storage, budget previews
  pages/        Discover, Workspace, MyTrips
  styles/       design tokens and responsive styles
public/         attributed destination photography and favicon
tests/          browser flows against the real backend
```

See `../docs/FRONTEND_REDESIGN.md` for design decisions and existing backend contracts. Photo sources and licenses are listed at `/photo-credits.html`. The Vite development proxy is for local development; a public deployment still needs a backend origin/reverse proxy and the deployment work identified in the repository audit.

## Fonts

Complete Lora and Manrope WOFF faces are bundled in `public/fonts/`, with their OFL licenses and source hashes. This preserves Vietnamese accents in both composed and combining text, including italic headings, without mixing in system-font glyphs. Fontsource subset dependencies were removed. Rebuilding the font assets is optional and requires fontTools; see `public/fonts/README.md`. `tests/fonts.spec.ts` audits the fonts actually used by Chrome and captures desktop/tablet/mobile typography screenshots.
