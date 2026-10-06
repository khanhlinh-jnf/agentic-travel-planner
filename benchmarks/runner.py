"""Run: python -m benchmarks.runner --output benchmarks/reports/latest"""

import argparse
import asyncio
import json
import math
import random
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from app.config import settings
from app.prompts.registry import PromptRegistry
from app.schemas import PlanNarrative, RevisionIntent, TripRequest, TripRequestPatch
from app.services.cost_metrics import count_tokens, input_breakdown, tokenizer_name
from app.services.llm import _fallback_narrative, heuristic_revision, heuristic_trip_patch
from app.services.observability import current_run, run_scope
from app.services.response_cache import (
    CacheOutcome,
    GeminiEmbedder,
    LexicalEmbedder,
    ResponseCache,
    SQLiteCache,
    digest,
)
from benchmarks.dataset import replay

SCHEMAS = {
    "trip_intake": TripRequestPatch,
    "revision_router": RevisionIntent,
    "itinerary_planner": PlanNarrative,
}
# Deliberately assumed rates, unrelated to provider pricing or free-tier billing.
SIMULATED_RATES = {"input": 1.0, "output": 4.0}


def offline_generate(feature, variables):
    if feature == "trip_intake":
        return heuristic_trip_patch(variables["user_message"])
    if feature == "revision_router":
        return heuristic_revision(variables["user_message"])
    request = TripRequest.model_validate_json(variables["trip_request"])
    return _fallback_narrative(request, [], variables["revision_instruction"])


def normalized(output):
    value = output.model_dump(mode="json")
    value.pop("free_text_constraints", None)
    return value


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * pct) - 1)] if ordered else None


def totals(rows):
    costs = [r["generation_cost_estimate_usd"] for r in rows]
    known = all(c is not None for c in costs)
    layers = Counter(r["cache_layer"] for r in rows)
    return {
        "requests": len(rows),
        "generation_calls": layers["miss"],
        "exact_hits": layers["exact"],
        "semantic_hits": layers["semantic"],
        "hit_rate": (layers["exact"] + layers["semantic"]) / len(rows),
        "input_tokens": sum(r["input_tokens"] for r in rows),
        "output_tokens": sum(r["output_tokens"] for r in rows),
        "generation_cost_estimate_usd": sum(costs) if known else None,
        "cost_per_request_p50_usd": percentile(costs, 0.50) if known else None,
        "cost_per_request_p99_usd": percentile(costs, 0.99) if known else None,
        "latency_p50_ms": percentile([r["latency_ms"] for r in rows], 0.50),
        "latency_p99_ms": percentile([r["latency_ms"] for r in rows], 0.99),
        "output_agreement": sum(r["agrees_with_reference"] for r in rows) / len(rows),
        "cache_errors": sum(bool(r["cache_error"]) for r in rows),
    }


def experiment(dataset, **kwargs):
    return asyncio.run(_experiment(dataset, **kwargs))


async def _experiment(
    dataset,
    *,
    mode="offline",
    model="gemini-3.5-flash-lite",
    threshold=0.93,
    max_calls=600,
    min_interval=6.1,
):
    source = {
        str(path.relative_to(settings.project_root)): digest(path.read_text("utf-8"))
        for directory in ("app", "benchmarks", "evals")
        for path in sorted((settings.project_root / directory).rglob("*.py"))
    }
    sut = embedder = None
    reference = {}
    with ExitStack() as stack, tempfile.TemporaryDirectory(prefix="travel-benchmark-") as folder:
        for name, value in {
            "prompt_backend": "local",
            "prompt_ab_enabled": False,
            "langfuse_enabled": False,
            "response_cache_enabled": False,
            "cost_budget_enabled": False,
        }.items():
            stack.enter_context(patch.object(settings, name, value))
        if mode == "gemini":
            if not settings.gemini_api_key:
                raise ValueError("GEMINI_API_KEY is required for an explicit live benchmark")
            from evals.gemini_sut import GeminiSUT

            sut = GeminiSUT(
                settings.gemini_api_key, model, max_calls=max_calls, min_interval=min_interval
            )
            stack.callback(sut.close)
            embedder = GeminiEmbedder(
                settings.gemini_api_key, settings.semantic_embedding_model, budget=sut.budget
            )
            stack.callback(embedder.close)
        scenarios, prompt_artifacts = {}, {}
        for scenario in ("none", "exact", "exact_semantic"):
            engine = ResponseCache(
                SQLiteCache(Path(folder) / f"{scenario}.sqlite3"),
                embedder=(embedder or LexicalEmbedder()) if scenario == "exact_semantic" else None,
                threshold=threshold,
            )
            rows = []
            embed_before = embedder.calls if embedder else 0
            for item in dataset["requests"]:
                feature, variables = item["feature"], item["variables"]
                prompt = PromptRegistry().local(feature)
                prompt_artifacts[feature] = {
                    "version": prompt.version,
                    "sha256": digest({"messages": prompt.messages, "config": prompt.config}),
                }
                schema = SCHEMAS[feature]
                tokens = {"input_tokens": 0, "output_tokens": 0, "cost": 0.0}
                breakdown = input_breakdown(prompt, variables, schema)

                def generate(
                    feature=feature,
                    schema=schema,
                    variables=variables,
                    tokens=tokens,
                    breakdown=breakdown,
                ):
                    if sut:
                        output = sut.generate(feature, schema, variables)
                        usage = current_run().generations[-1]
                        tokens.update(
                            input_tokens=usage["input_tokens"],
                            output_tokens=usage["output_tokens"],
                            cost=usage["cost_usd"],
                        )
                    else:
                        output = offline_generate(feature, variables)
                        inp = breakdown["compiled_input_tokens"] + breakdown["parts"]["schema"]
                        out = count_tokens(output.model_dump_json())
                        tokens.update(
                            input_tokens=inp, output_tokens=out, cost=(inp + 4 * out) / 1e6
                        )
                    return output

                started = perf_counter()
                with run_scope(f"bench-{scenario}-{item['id']}", item["user_id"], "benchmark"):
                    if scenario == "none":
                        output, outcome = generate(), CacheOutcome()
                    else:
                        output, outcome = engine.execute(
                            prompt,
                            schema,
                            variables,
                            model=model if sut else "offline-simulated-model",
                            params={
                                "temperature": 0,
                                "max_completion_tokens": prompt.config["max_completion_tokens"],
                            },
                            user_scope=item["user_id"],
                            call=generate,
                        )
                latency = (perf_counter() - started) * 1000
                if scenario == "none":
                    reference[item["id"]] = normalized(output)
                agrees = normalized(output) == reference[item["id"]]
                echo_ok = (
                    feature != "trip_intake"
                    or outcome.layer != "semantic"
                    or output.free_text_constraints == [variables["user_message"]]
                )
                rows.append(
                    {
                        "id": item["id"],
                        "feature": feature,
                        "kind": item["kind"],
                        "user_id": item["user_id"],
                        "prompt_version": prompt.version,
                        "model": model if sut else "offline-simulated-model",
                        "cache_layer": outcome.layer,
                        "cache_error": outcome.error,
                        "similarity": outcome.similarity,
                        "matched_text": outcome.matched_text,
                        "query": variables.get("user_message"),
                        "output": output.model_dump(mode="json"),
                        "output_sha256": digest(output.model_dump(mode="json")),
                        "input_tokens": tokens["input_tokens"],
                        "output_tokens": tokens["output_tokens"],
                        "generation_cost_estimate_usd": tokens["cost"],
                        "latency_ms": round(latency, 3),
                        "input_breakdown_estimate": breakdown,
                        "agrees_with_reference": agrees and echo_ok,
                    }
                )
            groups = defaultdict(list)
            user_groups = defaultdict(list)
            for row in rows:
                groups[row["feature"]].append(row)
                user_groups[row["user_id"]].append(row)
            hits = [r for r in rows if r["cache_layer"] == "semantic"]
            audit = random.Random(7).sample(hits, min(10, len(hits)))
            scenarios[scenario] = {
                "summary": totals(rows),
                "by_feature": {key: totals(value) for key, value in groups.items()},
                "by_user": {key: totals(value) for key, value in user_groups.items()},
                "net_cost_estimate_usd": None
                if sut and scenario == "exact_semantic"
                else totals(rows)["generation_cost_estimate_usd"],
                "requests": rows,
                "embedding_api_calls": embedder.calls - embed_before if embedder else 0,
                "embedding_cost_usd": None if sut and scenario == "exact_semantic" else 0.0,
                "semantic_audit": {
                    "type": "automated output parity; human review pending",
                    "seed": 7,
                    "sample_size": len(audit),
                    "samples": audit,
                },
            }
        return {
            "dataset": {k: v for k, v in dataset.items() if k != "requests"},
            "mode": mode,
            "created_at": datetime.now(UTC).isoformat(),
            "source_sha256": digest(source),
            "tokenizer": tokenizer_name(),
            "prompt_artifacts": prompt_artifacts,
            "threshold": threshold,
            "scenarios": scenarios,
            "simulated_rates_usd_per_million": SIMULATED_RATES if not sut else None,
            "actual_api_calls": sut.budget.calls if sut else 0,
            "actual_bill_usd": 0.0 if not sut else None,
            "limitations": [
                "Synthetic traffic; observed hit rate is not a forecast.",
                "Offline token counts, dollar estimates and local latency are simulations.",
                "cl100k_base is not Gemini's billing tokenizer.",
                "Lexical proxy threshold is not calibrated for Gemini embeddings.",
                "Output parity is not a replacement for quality evaluation or human review.",
                "Live generation estimates exclude embedding cost; net savings stay unknown.",
            ],
        }


def markdown(report):
    lines = [
        "# Cost and caching benchmark",
        "",
        f"Mode: **{report['mode']}**. "
        f"API calls: {report['actual_api_calls']}. Actual bill: {report['actual_bill_usd']}.",
        f"Dataset: `{report['dataset']['version']}`, SHA256 `{report['dataset']['sha256']}`.",
        "",
        "| Scenario | Requests | Generations | Exact | Semantic | Hit rate | "
        "Generation USD estimate | Tokens in/out | Local p50/p99 ms | Output agreement |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, scenario in report["scenarios"].items():
        s = scenario["summary"]
        cost = s["generation_cost_estimate_usd"]
        usd = f"{cost:.6f}" if cost is not None else "unknown"
        lines.append(
            f"| {name} | {s['requests']} | {s['generation_calls']} | {s['exact_hits']} | "
            f"{s['semantic_hits']} | {s['hit_rate']:.0%} | {usd} | "
            f"{s['input_tokens']}/{s['output_tokens']} | "
            f"{s['latency_p50_ms']:.2f}/{s['latency_p99_ms']:.2f} | {s['output_agreement']:.0%} |"
        )
    lines += [
        "",
        "Estimated rates and input breakdown are in report.json. "
        "Per-feature, model, user and prompt version metrics are retained per request.",
        "",
    ]
    lines += [f"- {note}" for note in report["limitations"]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/reports/latest"))
    parser.add_argument("--mode", choices=("offline", "gemini"), default="offline")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--threshold", type=float, default=0.93)
    parser.add_argument("--max-model-calls", type=int, default=600)
    parser.add_argument("--min-call-interval", type=float, default=6.1)
    args = parser.parse_args()
    dataset = replay()
    report = experiment(
        dataset,
        mode=args.mode,
        model=args.model,
        threshold=args.threshold,
        max_calls=args.max_model_calls,
        min_interval=args.min_call_interval,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "replay.json").write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2), "utf-8"
    )
    (args.output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), "utf-8"
    )
    (args.output / "report.md").write_text(markdown(report), "utf-8")
    print(
        json.dumps(
            {name: value["summary"] for name, value in report["scenarios"].items()}, indent=2
        )
    )
    if args.mode == "offline" and any(
        s["summary"]["output_agreement"] != 1 or s["summary"]["cache_errors"]
        for s in report["scenarios"].values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
