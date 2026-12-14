# Sage UI refinement

Software: Vietnamese consumer travel planner. Refine existing React/Vite components; preserve backend contracts, agent workflows and current travel-first navigation.

Visual direction: the five supplied PNGs have been inspected. Use Option A from 01_background_concepts.svg: ivory/sage gradient, asymmetric translucent polygons and right-hand contour ellipses. Follow 02 for separate raised panels and 03 for flight hierarchy. User's supplied palette and typography override skill-generated palettes and marketing-page hero rules.

1. Capture the same locally generated offline test trip before changes at 1440×900 and 1920×1080, plus mobile; keep session state for comparable after captures, without changing production data.
2. Bundle complete Be Vietnam Pro regular/medium/semibold/bold faces with license; preserve Lora destination headings and test Vietnamese NFC/NFD glyph coverage.
3. Update shared tokens; add a focused refinement stylesheet for background, panel layout, typography and related cards across Discover, Workspace and My Trips. Retain resizing, focused views, map synchronization, forms and states.
4. Refine flight totals/route information using actual existing values only. Change initial desktop panel sizing to viewport-aware 23:47:28 proportions with 14px resizing channels.
5. Build and run relevant Chrome workflow, font, accessibility and responsive tests. Capture after images at identical sizes and 100% zoom, inspect and correct overflow, contrast or interaction failures. Record limitations honestly.
