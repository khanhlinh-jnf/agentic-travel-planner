# Evaluation implementation plan — 2026-10-06

Scope: complete Module3/Class18 for the travel planner. Preserve the existing
uncommitted work. No deployment or publishing is part of this task.

| Step | Work | Acceptance evidence |
|---|---|---|
| 1 | Repair YAML; review all 50 cases and expectations; pin evaluation date; isolate memory and frozen provider snapshots | Typed dataset loads; case review ledger; fixture integrity checks; future wall clocks do not change results |
| 2 | Reproduce late-flight regression; distinguish unavailable inventory from valid matches | Hard constraints never silently fall back to incompatible flights; initial/revision regression tests; full deterministic report |
| 3 | Preserve per-turn output, failures and exact configuration; select planner v1/v2 explicitly | JSON + readable Markdown; dataset/fixture/prompt hashes, effective models, clock and case IDs |
| 4 | Repeat baseline; compute observed variance; compare compatible candidate reports; demonstrate a regression | Versioned deterministic full and PR baselines; CLI exits 0 for identical candidate and 1 for injected regression |
| 5 | Integrate baseline into PR workflow; document quality experiment and remaining human review | Local lint/tests pass; workflow reads tracked baseline; reproducible commands |

Quality experiments require an agreed API spending cap. Use frozen travel data,
never live search. Compare v1/v2 on the same quality cases; repeat the chosen
configuration 3–5 times with judge cache bypassed. Report cost, missing judgments,
fallbacks and unknown usage. A deterministic baseline is not a quality baseline.

Do not label the synthetic seed set `frozen` or human-reviewed merely because tests
pass. Agent review, dataset freeze, human judge calibration and live-provider
validation are separate evidence. Record outstanding items explicitly.

Risks to address:
- Current YAML joins two case definitions at line 401.
- Current mock inventory has no SGN–DAD departure after 18:00; adding coverage
  requires a new fixture snapshot, not rewriting the old fixture silently.
- Validation and intake use the wall clock; evaluation must pin both.
- Current scorer skips plan constraints if the plan is absent and accepts venue
  names from unrelated fixture destinations.
- Current gate can silently skip missing slices/judge coverage, and current CI
  does not supply a baseline.
- Cache reuse can hide judge variance in repeated quality runs.

Progress and final verification will be recorded below.

## Result

Completed offline on 2026-10-06:
- YAML repaired; all 50 cases recorded in `EVALUATION_DATASET_REVIEW.md`.
- Corrected conflicting booking-revision expectations. Dataset stays `draft`.
- Independent fixture v2 includes an evening flight. Original fixture v1 and
  product demo inventory are unchanged. Explicit line endings preserve byte hashes
  on Windows/Linux checkouts.
- Hard flight filters reject incompatible/missing times instead of selecting a
  conflicting flight. Mock return-time arithmetic supports a fourth option.
- Intake/validation clocks are pinned; checkpoint dates stay builtin dates;
  evaluation memory is temporary and isolated.
- Reports retain actual per-turn output, rule details and configuration hashes.
- Full deterministic suite: 30/30 on each of three independent final runs.
- Deterministic baseline observed overall sigma: 0; drop tolerance: 0.02.
- Independent PR subset: 27/27. Full/PR baseline CLI gates both exit 0.
- Real workflow negative control bypasses flight constraints: `ATP_PLAN_007`
  and `ATP_REVISION_002` fail; CLI regression gate exits 1 despite aggregate
  pass rate remaining above the provisional 90% absolute floor.
- Full tests: 44 passed; Ruff and `git diff --check` passed.
- PR workflow compares against the checked-in baseline and publishes an Actions
  summary. Manual quality workflow uses Gemini, without an OpenAI secret.

Evidence:
- `evals/baselines/deterministic_v1_full.json`
- `evals/baselines/deterministic_v1_pr.json`
- `evals/reports/final_experiment/deterministic_v1_run{1,2,3}.{json,md}`
- `evals/reports/pr_candidate.{json,md}`
- `evals/reports/final_experiment/negative_control.{json,md}`
- `evals/reports/final_experiment/{gate_evidence,cli_gate_evidence}.json`

User chose Gemini free tier. Added an evaluation-only Gemini SUT adapter plus a
shared request cap/pacing policy for generation and judge, with no OpenAI fallback.
Mocked tests prove schema handling, adapter isolation and the call cap.

Still pending: the repo has no `GEMINI_API_KEY`. Gemini smoke was attempted and
stopped before any model API call. Live quality baseline, prompt v1/v2 comparison,
judge variance and a degraded-prompt experiment therefore have not been run.
See `EVALUATION_RUNBOOK.md` for the prepared commands. Human review/calibration
and GitHub required-check configuration are not claimed complete.
