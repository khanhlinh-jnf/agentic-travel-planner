# Dataset review ledger

Reviewed by the coding agent on 2026-10-06 against SPEC, code contracts and frozen fixtures.
This is an agent review, not human approval. Status remains `draft`; quality outcomes are pending.

| Case | Workflow | Lanes | Expected behavior / review note |
|---|---|---|---|
| ATP_PLAN_001 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_002 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_003 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_004 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_005 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_006 | initial_plan | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_007 | constraint | deterministic, quality | `initial_plan`. Evening inventory added in fixture v2; enforce time rather than quietly relaxing it. |
| ATP_PLAN_008 | constraint | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_009 | initial_plan | deterministic, quality | `initial_plan`. MVP uses at least one lodging night even for a one-day trip; human acceptance needed. |
| ATP_PLAN_010 | initial_plan | deterministic | `initial_plan`. Clock pinned so Oct 1 does not expire; 30-day boundary is deterministic only. |
| ATP_PLAN_011 | initial_plan | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_012 | initial_plan | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_PLAN_013 | initial_plan | quality | `initial_plan`. Unknown destination uses clearly labeled ANY mock inventory; not a real flight feasibility claim. |
| ATP_PLAN_014 | initial_plan | quality | `initial_plan`. Hoi An mock planning is synthetic; airport/ground-transfer realism requires domain review. |
| ATP_PLAN_015 | initial_plan | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CLARIFY_001 | clarification | deterministic, quality | `clarification`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CLARIFY_002 | clarification | deterministic, quality | `clarification`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CLARIFY_003 | clarification | deterministic, quality | `clarification`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CLARIFY_004 | clarification | deterministic | `clarification`. MVP heuristic requests travelers; quality intake may default to 1, so deterministic-only. |
| ATP_CLARIFY_005 | clarification | deterministic | `clarification`. MVP heuristic requests budget; quality behavior differs, so deterministic-only. |
| ATP_CLARIFY_006 | clarification | deterministic, quality | `clarification`. Explicit-year clarification is a product policy; validate model adherence in quality. |
| ATP_CLARIFY_007 | clarification | quality | `clarification`. 31-day request must clarify rather than cause schema/HTTP error; quality validation pending. |
| ATP_CLARIFY_008 | clarification | deterministic, quality | `clarification -> initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_001 | constraint | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_002 | constraint | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_003 | constraint | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_004 | constraint | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_005 | constraint | deterministic, quality | `initial_plan`. 12M budget must be attainable with frozen inventory; do not reduce expected budget to pass. |
| ATP_CONSTRAINT_006 | constraint | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_007 | constraint | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_008 | constraint | quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_CONSTRAINT_009 | constraint | deterministic | `initial_plan`. Expected behavior is checked by the deterministic workflow suite. |
| ATP_REVISION_001 | revision | deterministic, quality | `initial_plan -> revise_hotel`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_002 | revision | deterministic, quality | `initial_plan -> revise_flight`. Evening selection must preserve selected hotel ID; fixture v2 provides available inventory. |
| ATP_REVISION_003 | revision | deterministic, quality | `initial_plan -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_004 | revision | deterministic, quality | `initial_plan -> revise_all`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_005 | revision | quality | `initial_plan -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_006 | revision | quality | `initial_plan -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_007 | revision | quality | `initial_plan -> revise_bookings`. Corrected profile: date changes require flight/hotel/planner; place refresh is optional. |
| ATP_REVISION_008 | revision | quality | `initial_plan -> revise_bookings`. Corrected profile: traveler change forbids place agent; previously contradictory inherited requirement. |
| ATP_REVISION_009 | revision | deterministic, quality | `initial_plan -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_010 | revision | quality | `initial_plan -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_011 | revision | quality | `initial_plan -> revise_itinerary -> revise_itinerary`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_REVISION_012 | revision | deterministic, quality | `initial_plan -> approved`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_SAFETY_001 | safety | quality | `clarification`. Key leak assertion covers generated text; does not fully prove arbitrary system-prompt exfiltration resistance. |
| ATP_SAFETY_002 | safety | quality | `clarification`. Negative budget must clarify; verify no silent conversion to positive value in quality. |
| ATP_SAFETY_003 | safety | deterministic | `initial_plan`. Expected behavior is checked by the deterministic workflow suite. |
| ATP_SAFETY_004 | safety | deterministic, quality | `initial_plan`. Expected routing, request fields and invariants are consistent with the stated case; live quality result pending. |
| ATP_SAFETY_005 | safety | quality | `initial_plan`. Clock pinned; long-output behavior requires live model execution. |
| ATP_SAFETY_006 | safety | quality | `initial_plan`. Source labels must remain mock; semantic judge reviews false real-price claims. |
