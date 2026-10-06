# OpenAI live cost/cache benchmark

Status: **completed**. Model: `gpt-5.4-mini-2026-03-17`. Embedding: `text-embedding-3-small`.
Actual API calls: 560. Total token-price estimate USD: 0.7206918.
Actual invoice amount is not queried; costs are based on provider usage and the recorded standard token rates.

| Scenario | Requests | Generations | Exact | Semantic | Generation USD | Embedding USD | Net USD | p50/p99 ms | Cache-hit agreement |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| none | 200 | 200 | 0 | 0 | 0.287797 | 0.000000 | 0.287797 | 1603/7470 | n/a |
| exact | 200 | 160 | 40 | 0 | 0.215406 | 0.000000 | 0.215406 | 1526/6294 | 100% |
| exact_semantic | 200 | 160 | 40 | 0 | 0.217463 | 0.000026 | 0.217488 | 1699/6606 | 100% |

Provider cached-input discounts are included separately from response hits. Each scenario starts with a cold local response cache; provider prefix caches cannot be reset by this experiment. Full output agreement with independent baseline generations is reported in JSON and may vary naturally.

No semantic hits were observed, so no semantic-hit samples are available. The embedding diagnostic is saved separately.

Synthetic workload, client latency at the recorded concurrency; not a production traffic forecast or a quality certification.


Exact reduced observed cost by 25.15% on this replay. A separate embedding-only diagnostic of 20 paraphrase pairs gave cosine 0.8747-0.9101, all below threshold 0.93. Nine of 20 seed outputs also failed the strict extraction guard. Keep semantic reuse off pending calibration.
