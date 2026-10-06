# Cost benchmark and caching — Module3/Class19

Scope: measure and reduce LLM operating cost, separate from trip budget (VND).
Preserve existing evaluation work. Label offline results as simulations, never
provider bills or proven savings. OpenAI live measurement was subsequently
authorized; its evidence is recorded below separately from offline results.

| Step | Implementation | Acceptance evidence |
|---|---|---|
| 1 | Versioned replay of 200 requests: 140 seeds, 40 exact repeats, 20 nearby variants | Identical ordered replay and prompt versions across configurations; input/context breakdown |
| 2 | Exact response cache with TTL, user isolation, prompt artifact/model/schema/parameter/input fingerprints | Cache hits make no provider call; TTL, model/evidence/version changes force misses; malformed entries rejected |
| 3 | Guarded semantic cache with cosine search and injectable embeddings | Dates, numbers, negation, revisions, unknown intent and conversation context bypass; compatible scope required; sample 10 hits |
| 4 | Replay none / exact / exact+semantic and report cost/tokens/latency p50/p99 | JSON + Markdown on the same replay; cold independent caches; output correctness and false-hit audit |
| 5 | Daily per-user admission budget and monthly threshold alerts | Atomic reservation/settlement under concurrency; cache hits do not consume model budget; unknown prices never become zero |
| 6 | Integrate into OpenAI and Gemini evaluation calls, documentation and regression checks | Tests/lint pass; existing deterministic eval still passes with defaults |

Storage: SQLite provides a persistent local path without external services;
Redis backend implements expiring exact entries and a bounded vector index when
configured. Docker daemon is currently unavailable, so Redis integration cannot
be claimed exercised until a server is available.

Semantic production embeddings: Gemini `gemini-embedding-001`, explicit opt-in.
Offline embedding: deterministic lexical feature hashing, labeled a proxy, not
trained semantic embeddings. Threshold and proxy hit rates are not transferable
to production. Semantic reuse is restricted to standalone intake text with a
closed vocabulary and identical extracted route/interests/pace plus context.
Full itineraries, live prices and multi-turn revisions use exact caching only.

Benchmark traffic is synthetic, not a claim about real usage distribution. No
cache-enabled configuration becomes the default without measured quality/cost
evidence. Cascade is an optional follow-up after cache measurements.

## Verification log

Offline replay completed: 200 requests, 40 exact hits, 20 additional semantic
proxy hits, 100% output agreement on the checked fields. Input workload spans
140 intake / 30 revision / 30 planner requests across 5 users. Replay manifest
pins the canonical dataset hash. Report includes input/output tokens, cost and
latency p50/p99, per-feature/user aggregates, and an automated 10-hit audit.

Assumed generation costs: none $0.379922, exact $0.293842, exact+proxy $0.264961.
Actual model API calls: 0. Actual model API spend: $0. No claim of real provider
savings, production semantic calibration or latency improvement follows from
these simulations. See COST_CACHING_RUNBOOK.md for reproduction and limitations.

Added guard tests, version/user/context/TTL invalidation, concurrent single-flight,
corrupt/unavailable cache handling, atomic budget admission, settlement/alerts,
API 429 and Gemini/OpenAI adapter coverage. Existing evaluation gate is rerun
after integration; final test and gate evidence is recorded in the runbook.
Final checks: 72 tests passed; Ruff passed; deterministic PR suite 27/27 passed
and baseline regression gate passed. Snapshot: benchmarks/baselines/offline_v1.json.

Remaining external verification: Gemini replay and embedding prices/threshold
calibration, human audit, Redis server integration, distributed-worker behavior.
Optimization defaults stay off. The user subsequently authorized the configured
OpenAI key for live measurement; Gemini requests remain deferred.

## Authorized OpenAI measurement — 2026-10-06

Added a separate live runner with bounded concurrency, shared call/USD admission
caps, per-request evidence, provider usage, and separately priced OpenAI embeddings.
Replayed all 200 inputs in each of three configurations: 560 API calls, no errors,
estimated token cost $0.7206918 (excluding preflight/diagnostic).

Measured costs: none $0.2877975, exact $0.2154060, exact+semantic $0.2174883.
Exact had 40 hits and approximately 25.15% observed cost reduction; all cache
hits matched their source outputs. Semantic added zero hits: fresh-pair diagnostic
cosines were below 0.93 and strict output guards rejected 9/20 candidate seeds.
This replaces any expectation that the proxy's 30% hit rate would transfer to
production embeddings. Keep semantic off pending representation and threshold
calibration. Snapshot: benchmarks/baselines/openai_live_v1.json.
Final checks: 75 tests passed and Ruff passed. The implementation and measured
snapshots are prepared for the user-requested commit/push.
