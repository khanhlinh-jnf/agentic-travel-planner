# React frontend: local product experience

Kind: consumer travel planning application; React + TypeScript + Vite client of the existing FastAPI API.

## Design decisions

The user's brief supplies the design system: canvas `#F5F3EE`, surface `#FFFEFA`, ink `#202C27`, forest `#285B49`, terracotta `#D98660`; Manrope interface typography and editorial serif headlines. The original Instrument Serif was replaced with Lora during the font correction below because its character coverage does not include Vietnamese. Restrained corners, fine borders, destination photographs, concise top navigation. UI/UX Pro Max and design-taste-frontend were consulted. Their marketing-page recipes, random palette selection, effects, full-screen section requirements and generated gradient recommendations do not apply to the user's explicit consumer workspace brief. The React stack query had no verified match; implementation follows the skill's general accessibility rules and the project's API contracts.

References studied: the four Dribbble shots in the brief, Mindtrip's public screen collection, and Wanderlog. Adopt editorial photography and a synchronized assistant/itinerary/map arrangement, without copying their assets or implementation. Voice: warm, concise Vietnamese; distinguish estimates, simulated evidence, confirmed actions and unavailable features.

## Screens and shared components

- Discover: photographic hero, natural-language composer, optional trip preferences, three destination prompts with dates relative to today.
- Workspace: task-level SSE activity, clarification/revision/approval, daily itinerary, synchronized Leaflet map, transport/accommodation selection and budget. Resizable and collapsible outer panels; focused tabs on smaller viewports.
- My trips: actual API results saved in browser storage, with explicit local-only persistence. Opening a saved trip checks the backend thread. After backend restart, retain a read-only snapshot and explain how to create a new trip.
- Shared tokens, buttons, dialogs, source labels, alerts, focus indicators, loading/empty/error states and reduced-motion rules.

## Existing backend contracts

- POST `/api/trips/start/stream`: `{message, user_id}`; SSE `progress`, `result`, `error`.
- POST `/api/trips/{thread_id}/resume/stream`: clarification `{message}`, revision `{action: "revise", message}`, approval with `selected_flight_id` and per-night `hotel_selection_ids`.
- GET `/api/trips/{thread_id}`: reconcile saved threads and interrupted streams.
- POST `/api/trips/{thread_id}/flight-booking-options` and `/hotel-details`: on-demand real provider lookups with disclosed fallbacks.
- GET `/api/capabilities`: non-secret configured mode information for honest demo labeling.

The original Streamlit client remains available. No booking/payment function is introduced. Edits are sent as real revision requests; no fake agent output or timestamps. Budget previews are calculated from existing backend prices and are labelled pending approval. Actual approved totals come back from the API.

## Map boundary

The existing contract does not include coordinates or a routing API. The map geocodes actual named places using Photon/OpenStreetMap, keeps a bounded local cache, and omits unresolved/generic places. Results are approximate and labelled accordingly. A map provider failure leaves the itinerary and provider map links usable. No invented pins, distances, travel times or route optimization. External maps/geocoding need network access; the itinerary itself does not depend on geocoding.

## Validation

Use the existing Python backend with mock flags explicitly set for cost-free end-to-end verification; the React application still talks to real FastAPI/LangGraph/MCP, not intercepted canned responses. Keep configured live keys and the user's `.env` untouched. Validate the TS production build, browser flows, accessibility, desktop/mobile screenshots, and affected backend contracts. Screenshots and browser reports go in ignored `.cache/` and `frontend/test-results/` directories. See the frontend README for local launch and tests.

### Verification evidence — 2026-12-13

- `npm run build`: TypeScript and production bundle passed. Leaflet is loaded as a separate chunk.
- `npm run format:check`: passed; TSX, styles and browser tests are formatted with Prettier.
- Backend regression: **75 passed**, with an isolated repository-local pytest temp directory. Ruff passed across the existing application, evaluation, benchmark, scripts, UI and test directories.
- Browser suite: **6 passed** against the actual offline-configured backend, including desktop and mobile axe checks, selective replanning without a flight re-search, provider lookups, approval, reload restoration, unavailable backend snapshots, keyboard/reduced-motion behavior, and real geocoded map marker selection synchronized with itinerary highlights. No model/search-provider credits consumed.
- Screenshots inspected at 1440, 1024, 768, 390 and 320px; workspace additionally checked in 844x390 landscape. Found and fixed transient contrast during text entrance, missing accessible name for the mobile new-trip button, small touch controls, native budget-step validation, and a dialog lifecycle issue under React StrictMode. The initial Instrument Serif/system-fallback approach was subsequently replaced by complete fonts as described below.
- `scripts/run_local.py` was launched on alternate ports 8003/5175, verified through the Vite `/api/capabilities` proxy, then stopped; both child listeners shut down. The review app remains on 8000/5173.
- Photography is served locally with credits; map tiles and Photon geocoding require network access. Map validation ran outside the restricted sandbox after it blocked external requests.

The optional design-taste skill checker returned **`GATE: ERROR`**: its consistency walk and screenshot checker timed out, and its copy extraction did not see the client-rendered `<main>`. It reported no failures in checks that ran, but those incomplete checks are **not claimed passed** and were not rerun, per the skill instruction. Independent Playwright screenshots, actual interaction tests and axe audits provide the validation described above.

Remaining boundaries: local/browser snapshots only; backend threads remain in memory; map locations are approximate; no route optimization or booking/payment; live model/provider availability and deployment hardening were outside this UI pass.

### Vietnamese font correction — 2026-12-13

Chrome's `CSS.getPlatformFontsForNode` showed Instrument Serif, Georgia and Times New Roman supplying glyphs inside the same Vietnamese heading. Instrument Serif's bundled metadata only declares Latin/Latin Extended coverage. Substituting Lora resolved precomposed text, but a regression probe also revealed fallback for decomposed combining sequences across the Google Fonts subset boundaries.

The application now serves complete local WOFF faces: Lora 400 regular/italic for editorial headings and Manrope 400/500/600/700 for UI. There are no font CDN calls or subset font imports. The files include upstream OFL licenses and a SHA-256 source manifest; `scripts/prepare_frontend_fonts.py` reproduces them using development-only fontTools. Hero font sizes and tracking were adjusted for Lora's metrics; tablet text is constrained to the area beside the photograph and destination cards align at their top edge.

`frontend/tests/fonts.spec.ts` was verified failing on the original mixed fonts, then passing with the complete faces. It checks the actual fonts used by Chrome for headings and Vietnamese uppercase/lowercase text in NFC and NFD, regular and italic; failed font requests; horizontal overflow; and headline/photograph overlap at desktop/tablet widths. Screenshots are `.cache/ui-review/fonts-fixed-{1440,1024,768,390,320}.png`, with glyph evidence in `font-glyph-audit.json`.
