"""python -m benchmarks.openai_runner --output benchmarks/reports/openai_live"""

import argparse
import asyncio
import json
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from app.config import settings
from app.prompts.registry import PromptRegistry
from app.services.observability import run_scope
from app.services.pricing import model_price
from app.services.response_cache import CacheOutcome, ResponseCache, SQLiteCache, digest
from benchmarks.dataset import replay
from benchmarks.openai_provider import LiveBudget, OpenAIEmbedder, OpenAIProvider
from benchmarks.runner import SCHEMAS, normalized, totals


def live_totals(rows):
    summary = totals(rows)
    hits = [r for r in rows if r["cache_layer"] != "miss"]
    summary.update(
        provider_cached_input_tokens=sum(r["cached_input_tokens"] for r in rows),
        failed_requests=sum(r["error"] is not None for r in rows),
        cache_hit_agreement=(
            sum(r["cache_hit_matches_source"] for r in hits) / len(hits) if hits else None
        ),
        cache_hit_mismatches=[r["id"] for r in hits if not r["cache_hit_matches_source"]],
    )
    return summary


def report_markdown(report):
    lines = [
        "# OpenAI live cost/cache benchmark",
        "",
        f"Status: **{report['status']}**. "
        f"Model: `{report['model']}`. Embedding: `{report['embedding_model']}`.",
        f"Actual API calls: {report['actual_api_calls']}. "
        f"Total token-price estimate USD: {report['total_estimated_api_cost_usd']}.",
        "Actual invoice amount is not queried; costs are based on provider usage and "
        "the recorded standard token rates.",
        "",
        "| Scenario | Requests | Generations | Exact | Semantic | "
        "Generation USD | Embedding USD | Net USD | p50/p99 ms | Cache-hit agreement |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    def usd(value):
        return f"{value:.6f}" if value is not None else "unknown"

    for name, scenario in report["scenarios"].items():
        s = scenario["summary"]
        agreement = s["cache_hit_agreement"]
        lines.append(
            f"| {name} | {s['requests']} | {s['generation_calls']} | {s['exact_hits']} | "
            f"{s['semantic_hits']} | {usd(s['generation_cost_estimate_usd'])} | "
            f"{usd(scenario['embedding_cost_usd'])} | {usd(scenario['net_cost_estimate_usd'])} | "
            f"{s['latency_p50_ms']:.0f}/{s['latency_p99_ms']:.0f} | "
            f"{format(agreement, '.0%') if agreement is not None else 'n/a'} |"
        )
    lines += [
        "",
        "Provider cached-input discounts are included separately from response hits. "
        "Each scenario starts with a cold local response cache; provider prefix caches "
        "cannot be reset by this experiment. Full output agreement with independent "
        "baseline generations is reported in JSON and may vary naturally.",
        "",
        "Semantic audit samples are in report.json; human review is pending.",
        "",
        "Synthetic workload, client latency at the recorded concurrency; "
        "not a production traffic forecast or a quality certification.",
    ]
    if report.get("abort_reason"):
        lines += ["", f"Aborted: {report['abort_reason']}"]
    return "\n".join(lines) + "\n"


async def run_live(
    output,
    *,
    model=None,
    workers=6,
    max_calls=600,
    max_usd=5,
    min_interval=0.2,
    threshold=0.93,
    provider_factory=OpenAIProvider,
):
    if not settings.primary_api_key:
        raise ValueError("Configured OpenAI API key is required")
    if not 1 <= workers <= 16:
        raise ValueError("workers must be between 1 and 16")
    model = model or (
        settings.llm_model if settings.llm_provider == "openai" else "gpt-5.4-mini"
    )
    dataset = replay()
    output = Path(output)
    if (output / "requests.jsonl").exists():
        raise ValueError("Use a fresh output directory to preserve prior live evidence")
    output.mkdir(parents=True, exist_ok=True)
    (output / "replay.json").write_text(json.dumps(dataset, ensure_ascii=False, indent=2), "utf-8")
    budget = LiveBudget(max_calls=max_calls, max_usd=max_usd, min_interval=min_interval)
    source = {
        path.relative_to(settings.project_root).as_posix(): digest(path.read_text("utf-8"))
        for directory in ("app", "benchmarks", "evals")
        for path in sorted((settings.project_root / directory).rglob("*.py"))
    }
    reference, prompt_artifacts = {}, {}
    report = {
        "mode": "openai",
        "status": "running",
        "model": model,
        "embedding_model": "text-embedding-3-small",
        "created_at": datetime.now(UTC).isoformat(),
        "dataset": {k: v for k, v in dataset.items() if k != "requests"},
        "source_sha256": digest(source),
        "prompt_artifacts": prompt_artifacts,
        "workers": workers,
        "threshold": threshold,
        "limits": {"max_calls": max_calls, "max_usd": max_usd, "min_interval": min_interval},
        "pricing": {
            model: model_price(model),
            "text-embedding-3-small": model_price("text-embedding-3-small"),
        },
        "pricing_verified": "2026-10-06",
        "pricing_sources": [
            "https://developers.openai.com/api/docs/models/gpt-5.4-mini",
            "https://developers.openai.com/api/docs/models/text-embedding-3-small",
        ],
        "actual_bill_usd": None,
        "scenarios": {},
        "actual_api_calls": 0,
        "total_estimated_api_cost_usd": 0.0,
        "error_count": 0,
        "admission_cost_with_unknown_usage_usd": 0.0,
    }

    def checkpoint():
        report["actual_api_calls"] = budget.calls
        report["admission_cost_with_unknown_usage_usd"] = budget.charged
        costs = [s["net_cost_estimate_usd"] for s in report["scenarios"].values()]
        report["total_estimated_api_cost_usd"] = (
            sum(costs) if all(cost is not None for cost in costs) else None
        )
        (output / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), "utf-8"
        )
        (output / "report.md").write_text(report_markdown(report), "utf-8")

    with ExitStack() as stack, tempfile.TemporaryDirectory(prefix="openai-benchmark-") as folder:
        for name, value in {
            "prompt_backend": "local",
            "prompt_ab_enabled": False,
            "langfuse_enabled": False,
        }.items():
            stack.enter_context(patch.object(settings, name, value))
        provider = provider_factory(settings.primary_api_key, model, budget)
        stack.callback(provider.close)
        embedder = OpenAIEmbedder(provider)
        try:
            for scenario in ("none", "exact", "exact_semantic"):
                engine = ResponseCache(
                    SQLiteCache(Path(folder) / f"{scenario}.sqlite3"),
                    embedder=embedder if scenario == "exact_semantic" else None,
                    threshold=threshold,
                )
                rows, scenario_outputs = [], {}
                start_tokens, start_calls, start_cost = (
                    embedder.tokens,
                    embedder.calls,
                    embedder.cost,
                )
                started_scenario = perf_counter()
                semaphore = asyncio.Semaphore(workers)
                stopped = asyncio.Event()

                async def request(
                    item,
                    scenario=scenario,
                    engine=engine,
                    rows=rows,
                    scenario_outputs=scenario_outputs,
                    semaphore=semaphore,
                    stopped=stopped,
                ):
                    async with semaphore:
                        if stopped.is_set():
                            return
                        feature, variables = item["feature"], item["variables"]
                        prompt = PromptRegistry().local(feature)
                        prompt_artifacts[feature] = {
                            "version": prompt.version,
                            "sha256": digest(
                                {"messages": prompt.messages, "config": prompt.config}
                            ),
                        }
                        schema = SCHEMAS[feature]
                        started = perf_counter()
                        outcome, result, error, fatal = CacheOutcome(), None, None, False
                        with run_scope(
                            f"openai-{scenario}-{item['id']}", item["user_id"], "benchmark"
                        ) as run:
                            try:

                                def generate():
                                    return provider.generate(prompt, schema, variables)

                                if scenario == "none":
                                    result = await asyncio.to_thread(generate)
                                else:
                                    result, outcome = await asyncio.to_thread(
                                        engine.execute,
                                        prompt,
                                        schema,
                                        variables,
                                        model=model,
                                        params={
                                            "provider": "openai",
                                            "max_completion_tokens": prompt.config[
                                                "max_completion_tokens"
                                            ],
                                        },
                                        user_scope=item["user_id"],
                                        call=generate,
                                    )
                            except Exception as exc:
                                error = {
                                    "type": type(exc).__name__,
                                    "status": getattr(exc, "status_code", None),
                                    "code": getattr(exc, "code", None),
                                }
                                fatal = error["status"] in {401, 403, 429} or (
                                    isinstance(exc, RuntimeError) and "cap reached" in str(exc)
                                )
                                if fatal:
                                    stopped.set()
                            run.status = "error" if error else "completed"
                        generations = [
                            g for g in run.generations if g.get("feature") != "semantic_embedding"
                        ]
                        usage = generations[-1] if generations else None
                        output_value = result.model_dump(mode="json") if result else None
                        if scenario == "none":
                            reference[item["id"]] = normalized(result) if result else None
                        if result:
                            scenario_outputs[item["id"]] = normalized(result)
                        is_hit = outcome.layer != "miss"
                        source_output = scenario_outputs.get(item["reference"])
                        hit_matches = bool(
                            result
                            and source_output is not None
                            and normalized(result) == source_output
                        )
                        if is_hit and outcome.layer == "semantic":
                            hit_matches = hit_matches and result.free_text_constraints == [
                                variables["user_message"]
                            ]
                        row = {
                            "id": item["id"],
                            "feature": feature,
                            "kind": item["kind"],
                            "reference": item["reference"],
                            "user_id": item["user_id"],
                            "prompt_version": prompt.version,
                            "cache_layer": outcome.layer,
                            "cache_error": outcome.error,
                            "similarity": outcome.similarity,
                            "matched_text": outcome.matched_text,
                            "query": variables.get("user_message"),
                            "output": output_value,
                            "input_tokens": usage["input_tokens"] if usage else 0,
                            "output_tokens": usage["output_tokens"] if usage else 0,
                            "cached_input_tokens": usage["cached_input_tokens"] if usage else 0,
                            "generation_cost_estimate_usd": usage["cost_usd"]
                            if usage
                            else (0.0 if is_hit else None),
                            "latency_ms": round((perf_counter() - started) * 1000, 3),
                            "agrees_with_reference": bool(
                                result and normalized(result) == reference.get(item["id"])
                            ),
                            "cache_hit_matches_source": hit_matches if is_hit else None,
                            "error": error,
                            "provider_usage": generations,
                            "embedding_usage": [
                                g
                                for g in run.generations
                                if g.get("feature") == "semantic_embedding"
                            ],
                        }
                        rows.append(row)
                        with (output / "requests.jsonl").open("a", encoding="utf-8") as file:
                            file.write(
                                json.dumps({"scenario": scenario, **row}, ensure_ascii=False) + "\n"
                            )
                        if len(rows) % 20 == 0 or error:
                            print(
                                f"[{scenario}] {len(rows)}/200; API={budget.calls}; "
                                f"admission_USD={budget.charged:.4f}; "
                                f"errors={sum(r['error'] is not None for r in rows)}",
                                flush=True,
                            )

                def save_scenario(
                    rows=rows,
                    scenario=scenario,
                    start_cost=start_cost,
                    start_calls=start_calls,
                    start_tokens=start_tokens,
                    started_scenario=started_scenario,
                ):
                    if not rows:
                        return
                    rows.sort(key=lambda row: row["id"])
                    embedding_cost = (
                        embedder.cost - start_cost
                        if embedder.cost is not None and start_cost is not None
                        else None
                    )
                    summary = live_totals(rows)
                    cost = summary["generation_cost_estimate_usd"]
                    report["scenarios"][scenario] = {
                        "summary": summary,
                        "requests": rows,
                        "embedding_api_calls": embedder.calls - start_calls,
                        "embedding_input_tokens": embedder.tokens - start_tokens,
                        "embedding_cost_usd": embedding_cost,
                        "net_cost_estimate_usd": (
                            cost + embedding_cost
                            if cost is not None and embedding_cost is not None
                            else None
                        ),
                        "elapsed_seconds": perf_counter() - started_scenario,
                        "by_feature": {
                            name: live_totals([r for r in rows if r["feature"] == name])
                            for name in sorted({r["feature"] for r in rows})
                        },
                        "semantic_audit": [r for r in rows if r["cache_layer"] == "semantic"][:10],
                    }
                    report["error_count"] = sum(
                        s["summary"]["failed_requests"] for s in report["scenarios"].values()
                    )
                    checkpoint()

                # Complete seeds before repeats, so concurrency cannot erase hit opportunities.
                for kind in ("seed", "exact_repeat", "near_repeat"):
                    await asyncio.gather(
                        *(request(item) for item in dataset["requests"] if item["kind"] == kind)
                    )
                    save_scenario()
                    if stopped.is_set():
                        report.update(status="aborted", abort_reason="API failure or admission cap")
                        checkpoint()
                        return report
            report["status"] = (
                "completed" if report["error_count"] == 0 else "completed_with_errors"
            )
            checkpoint()
        except BaseException as exc:
            report.update(status="aborted", abort_reason=type(exc).__name__)
            checkpoint()
            raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/reports/openai_live"))
    parser.add_argument("--model", default=None)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--max-model-calls", type=int, default=600)
    parser.add_argument("--max-usd", type=float, default=5)
    parser.add_argument("--min-call-interval", type=float, default=0.2)
    parser.add_argument("--threshold", type=float, default=0.93)
    args = parser.parse_args()
    report = asyncio.run(
        run_live(
            args.output,
            model=args.model,
            workers=args.workers,
            max_calls=args.max_model_calls,
            max_usd=args.max_usd,
            min_interval=args.min_call_interval,
            threshold=args.threshold,
        )
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "calls": report["actual_api_calls"],
                "cost_estimate_usd": report["total_estimated_api_cost_usd"],
            }
        ),
        flush=True,
    )
    if report["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
