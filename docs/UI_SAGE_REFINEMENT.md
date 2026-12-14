# Sage Topographic UI refinement

The five supplied PNGs in `../travel_ui_refs` were inspected before implementation, together with the accompanying SVGs. The implementation uses Option A only: ivory/sage depth, asymmetric translucent polygons, and right-weighted contour ellipses at 7% stroke opacity. The supplied flight card defines the information hierarchy; no example prices, routes, or agent events from the references were inserted into the application.

## Changes

- Shared palette, type scale, border, elevation and radius tokens. Complete Be Vietnam Pro 400/500/600/700 faces bundled locally with SIL OFL license and source hashes; Vietnamese-compatible Lora headings retained.
- One focused refinement stylesheet shared across Discover, Workspace and My Trips. Separate warm surfaces for the three panels, 14px resizing channels, viewport-aware default proportions, and independent panel scrolling.
- Larger flight times, actual segment airport codes and durations where supplied, total fare scope/traveler count, per-person prices. Accommodation and budget hierarchy updated consistently.
- Larger chat, navigation, metadata, itinerary, map-control and agent-execution text. Existing selection, targeted replanning, provider-photo states, map synchronization and approval flows retained.
- Automatic panel sizing follows viewport changes until the user explicitly resizes. Workspace height fits the available viewport, with a minimum readable height on short screens.

## Visual evidence

Before and after use the same local test trip. Browser zoom/visual viewport scale is 1 (100%). Captures are actual application screenshots, using the app's explicitly labeled offline mode and its local MCP server. Production data and `.env` were not changed.

| Viewport | Before | After |
| --- | --- | --- |
| 1440 × 900 | [PNG](../.cache/ui-review/sage-refinement/before-1440x900.png) | [PNG](../.cache/ui-review/sage-refinement/after-1440x900.png) |
| 1920 × 1080 | [PNG](../.cache/ui-review/sage-refinement/before-1920x1080.png) | [PNG](../.cache/ui-review/sage-refinement/after-1920x1080.png) |
| 390 × 844 | [PNG](../.cache/ui-review/sage-refinement/before-390x844.png) | [PNG](../.cache/ui-review/sage-refinement/after-390x844.png) |

Additional after captures: [Discover](../.cache/ui-review/sage-refinement/after-discover.png), [accommodation](../.cache/ui-review/sage-refinement/after-accommodation.png), [budget](../.cache/ui-review/sage-refinement/after-budget.png), [saved trips](../.cache/ui-review/sage-refinement/after-my-trips.png). Screenshots live in the ignored local `.cache` directory, not in the deployment bundle.

The original refinement still capped the workspace at 1840px and side panels at 420/560px. These caps have now been removed. Desktop margins use `clamp(24px, 2vw, 40px)`; the remaining width after two 14px resize channels is divided in the ratio 23:47:28, subject to minimum readable widths. Manual panel proportions are retained when the window changes size, while preserving at least 360px for details.

Latest measured panels (Assistant / Details / Map): 318 / 649 / 387px at 1440px; 426 / 870 / 519px at 1920px; 575 / 1176 / 701px at 2560px; 782 / 1598 / 952px at 3440px. Outer margins stay within 24–40px, and both panel gaps are 14px. No horizontal overflow or browser JavaScript errors were recorded. Latest captures: [1440px](../.cache/ui-review/sage-refinement/wide-fixed-1440.png), [1920px](../.cache/ui-review/sage-refinement/wide-fixed-1920.png), [2560px](../.cache/ui-review/sage-refinement/wide-fixed-2560.png). Measurements and collapse/keyboard checks are recorded in `.cache/ui-review/sage-refinement/wide-layout-checks.json`.

## Verification

- Production TypeScript/Vite build passed.
- 10 Chrome tests passed: core planning/editing/lookup/approval/restore flows, mobile/keyboard behavior, agent/MCP event grouping, provider image loading/failure, accessibility, and Vietnamese NFC/NFD glyph coverage without system-font fallback.
- After responsive sizing fixes, the affected workflow and mobile map synchronization tests were rerun: 2 passed.
- Visual review included both requested desktop resolutions, mobile, and the related Discover, accommodation, budget and saved-trip screens.

## Remaining limits

This pass verifies the UI with deterministic offline data through the real local MCP workflow. Live Gemini and remote travel providers were not re-tested as part of this visual refinement. External map tiles and geocoding still depend on third-party availability. The changes are local and have not been deployed to Render.
