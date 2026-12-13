"""CLI runner for deterministic and paid quality evaluation lanes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

from dotenv import load_dotenv

from evals.aggregate import aggregate, write_report
from evals.fixtures import validate_fixture_manifest
from evals.runtime import evaluation_runtime
from evals.schema import expectation, load_dataset
from evals.scorers import score_turn

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = REPO_ROOT / "evals" / "datasets" / "travel_planner_v1.yaml"


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _prompt_refs() -> dict[str, str]:
    refs = {}
    for path in sorted((REPO_ROOT / "prompts").glob("*/production.txt")):
        refs[path.parent.name] = path.read_text(encoding="utf-8").strip()
    return refs


def _source_hash() -> str:
    digest = hashlib.sha256()
    for folder in ("app", "evals"):
        for path in sorted((REPO_ROOT / folder).rglob("*.py")):
            digest.update(path.relative_to(REPO_ROOT).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _configure(
    lane: str, allow_paid: bool, fixture_dir: str, memory_path: str, sut_provider: str = "openai"
) -> None:
    load_dotenv(REPO_ROOT / ".env", override=False)
    os.environ["USE_MOCK_TRAVEL_DATA"] = "true"
    os.environ["USE_MOCK_LLM"] = "true" if lane == "deterministic" else "false"
    os.environ["LANGFUSE_ENABLED"] = "false"
    os.environ["PROMPT_BACKEND"] = "local"
    os.environ["USER_MEMORY_PATH"] = memory_path
    os.environ["MOCK_TRAVEL_DATA_DIR"] = fixture_dir
    os.environ["PROMPT_AB_ENABLED"] = "false"
    os.environ["PROMPT_LABEL"] = "production"
    os.environ["LOG_LEVEL"] = "WARNING"
    if lane == "quality":
        # An explicitly selected evaluation provider is independent of the app's default.
        os.environ["LLM_PROVIDER"] = sut_provider
        if sut_provider == "openai" and os.getenv("LLM_MODEL", "").startswith("gemini-"):
            os.environ["LLM_MODEL"] = "gpt-5.4-mini"
        if sut_provider == "gemini":
            if not os.getenv("GEMINI_API_KEY", "").strip():
                raise SystemExit("Set GEMINI_API_KEY in .env before Gemini quality evaluation.")
            return
        has_openai = bool(os.getenv("OPENAI_API_KEYS") or os.getenv("OPENAI_API_KEY"))
        if not allow_paid:
            raise SystemExit("Quality lane can call GPT. Re-run with --allow-paid.")
        if not has_openai:
            raise SystemExit("Quality lane requires OPENAI_API_KEYS or OPENAI_API_KEY.")


def _post_turn(client, case_id: str, thread_id: str | None, turn) -> tuple[dict, str]:
    if turn.action == "start":
        result = client.post(
            "/api/trips/start",
            json={"message": turn.message, "user_id": f"eval-{case_id.lower()}"},
        )
    else:
        payload: dict[str, Any] = {"message": turn.message}
        if turn.action in {"revise", "approve"}:
            payload["action"] = turn.action
        result = client.post(f"/api/trips/{thread_id}/resume", json=payload)
    if result.status_code != 200:
        raise RuntimeError(f"HTTP {result.status_code}: {result.text[:500]}")
    body = result.json()
    return body, body["thread_id"]


def _usage(responses: list[dict]) -> dict:
    seen = {}
    for response in responses:
        for run in response.get("observability", {}).get("runs", []):
            seen[run.get("run_id")] = run
    values = list(seen.values())
    known_cost = sum(float(run.get("known_cost_usd") or 0) for run in values)
    return {
        "elapsed_ms": sum(int(run.get("elapsed_ms") or 0) for run in values),
        "llm_calls": sum(int(run.get("llm_calls") or 0) for run in values),
        "input_tokens": sum(int(run.get("input_tokens") or 0) for run in values),
        "output_tokens": sum(int(run.get("output_tokens") or 0) for run in values),
        "known_llm_cost_usd": round(known_cost, 8),
        "unpriced_calls": sum(int(run.get("unpriced_calls") or 0) for run in values),
    }


def _run_case(client, case, dataset, allowed_places: set[str]) -> dict:
    started = perf_counter()
    thread_id = None
    responses = []
    turn_results = []
    previous_trace_length = 0
    previous_plan = None
    error = None
    try:
        for index, turn in enumerate(case.turns):
            response, thread_id = _post_turn(client, case.id, thread_id, turn)
            expected = expectation(dataset, turn)
            rules = score_turn(
                response,
                expected,
                trace_start=previous_trace_length,
                previous_plan=previous_plan,
                allowed_places=allowed_places,
            )
            turn_results.append(
                {
                    "turn": index + 1,
                    "action": turn.action,
                    "rules": rules,
                    "passed": all(rule["passed"] for rule in rules),
                    "actual": {
                        "status": response.get("status"),
                        "phase": response.get("phase"),
                        "interrupt": response.get("interrupt"),
                        "state": {
                            key: value
                            for key, value in response.get("state", {}).items()
                            if key
                            in {
                                "trip_request",
                                "trip_plan",
                                "trace",
                                "errors",
                                "warnings",
                                "validation_errors",
                                "missing_fields",
                            }
                        },
                    },
                }
            )
            responses.append(response)
            previous_trace_length = len((response.get("state") or {}).get("trace") or [])
            if (response.get("state") or {}).get("trip_plan"):
                previous_plan = response["state"]["trip_plan"]
    except Exception as exc:  # runner must report one bad case, not lose the suite
        error = f"{type(exc).__name__}: {exc}"
    return {
        "id": case.id,
        "title": case.title,
        "source": case.source,
        "slices": case.slices.model_dump(),
        "pr_subset": case.pr_subset,
        "turns": turn_results,
        "rules_passed": error is None
        and all(turn["passed"] for turn in turn_results)
        and len(turn_results) == len(case.turns),
        "passed": False,
        "error": error,
        "duration_ms": round((perf_counter() - started) * 1000),
        "usage": _usage(responses),
        "judge": None,
        "judge_skipped": None,
        "final_response": responses[-1] if responses else None,
    }


def _select_cases(dataset, lane: str, ids: set[str], pr_subset: bool, limit: int | None):
    cases = [case for case in dataset.cases if lane in case.lanes]
    if ids:
        cases = [case for case in cases if case.id in ids]
        missing = ids - {case.id for case in cases}
        if missing:
            raise SystemExit(f"Unknown or unavailable case ids for {lane}: {sorted(missing)}")
    if pr_subset:
        cases = [case for case in cases if case.pr_subset]
    return cases[:limit] if limit else cases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--lane", choices=["deterministic", "quality"], default="deterministic")
    parser.add_argument("--ids", default="", help="Comma-separated case IDs")
    parser.add_argument("--pr-subset", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--judge", action="store_true", help="Use Gemini semantic judge")
    parser.add_argument(
        "--allow-paid", action="store_true", help="Explicitly permit GPT/Gemini calls"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--append-history", action="store_true")
    parser.add_argument("--planner-version", type=int, choices=[1, 2])
    parser.add_argument("--no-judge-cache", action="store_true")
    parser.add_argument("--sut-provider", choices=["openai", "gemini"], default="gemini")
    parser.add_argument("--sut-model", default="gemini-3.5-flash-lite")
    parser.add_argument("--max-model-calls", type=int, default=180)
    parser.add_argument("--min-call-interval", type=float, default=6.1)
    parser.add_argument("--max-judge-calls", type=int)
    parser.add_argument(
        "--inject-fault",
        choices=["late-flight"],
        help="Evaluation-only negative control; bypass flight constraints",
    )
    args = parser.parse_args()
    if args.max_model_calls < 1 or args.min_call_interval < 0:
        parser.error("Model-call cap must be positive and interval nonnegative")
    if args.max_judge_calls is not None and args.max_judge_calls < 1:
        parser.error("Judge-call cap must be positive")

    if args.judge and args.sut_provider == "openai" and not args.allow_paid:
        raise SystemExit("Gemini judge can incur cost. Re-run with --judge --allow-paid.")
    dataset = load_dataset(args.dataset)
    manifest_path = REPO_ROOT / dataset.fixture_manifest
    manifest = validate_fixture_manifest(REPO_ROOT, manifest_path)
    with TemporaryDirectory(prefix="travel-eval-") as memory_dir:
        return run(args, dataset, manifest, memory_dir)


def run(args, dataset, manifest, memory_dir) -> int:
    _configure(
        args.lane,
        args.allow_paid,
        str(REPO_ROOT / manifest["provider_data_dir"]),
        str(Path(memory_dir) / "memory.json"),
        args.sut_provider,
    )
    allowed_places = {
        name for names in manifest.get("allowed_place_names", {}).values() for name in names
    }
    ids = {value.strip() for value in args.ids.split(",") if value.strip()}
    cases = _select_cases(dataset, args.lane, ids, args.pr_subset, args.limit)
    if not cases:
        raise SystemExit("No cases selected")

    # Imports happen after environment safety flags are set.
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app
    from evals.gemini_api import CallBudget

    gemini = None
    if args.lane == "quality" and args.sut_provider == "gemini":
        from evals.gemini_sut import GeminiSUT

        gemini = GeminiSUT(
            os.environ["GEMINI_API_KEY"],
            args.sut_model,
            max_calls=args.max_model_calls,
            min_interval=args.min_call_interval,
        )
    api_budget = (
        gemini.budget if gemini else CallBudget(args.max_model_calls, args.min_call_interval)
    )
    if args.judge and not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("Set GEMINI_API_KEY in .env before enabling the judge.")
    prompt_refs = _prompt_refs()
    prompt_refs["itinerary_planner"] = str(
        args.planner_version or int(prompt_refs["itinerary_planner"])
    )
    prompt_artifacts = {}
    for name, version in prompt_refs.items():
        path = REPO_ROOT / "prompts" / name / f"v{version}.yaml"
        prompt_artifacts[name] = {
            "version": int(version),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    results = []
    source_hash = _source_hash()
    dataset_hash = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    with (
        evaluation_runtime(
            dataset.evaluation_date, args.planner_version, gemini, bool(args.inject_fault)
        ),
        TestClient(app) as client,
    ):
        for position, case in enumerate(cases, 1):
            print(f"[{position}/{len(cases)}] {case.id}", flush=True)
            result = _run_case(client, case, dataset, allowed_places)
            if (
                args.judge
                and case.judge
                and result["final_response"]
                and result["final_response"].get("state", {}).get("trip_plan")
            ):
                max_calls = args.max_judge_calls or int(os.getenv("EVAL_MAX_JUDGE_CALLS", "5"))
                judged_so_far = sum(item.get("judge") is not None for item in results)
                if judged_so_far >= max_calls:
                    result["judge_skipped"] = f"EVAL_MAX_JUDGE_CALLS={max_calls} reached"
                else:
                    from evals.gemini_judge import judge_case

                    try:
                        result["judge"] = judge_case(
                            case.id,
                            [turn.message for turn in case.turns],
                            result["final_response"],
                            cache_dir=REPO_ROOT / ".eval_cache" / "gemini",
                            use_cache=not args.no_judge_cache,
                            budget=api_budget,
                        )
                    except Exception as exc:
                        result["judge_error"] = type(exc).__name__
            result["judge_required"] = args.judge and case.judge
            result["passed"] = (
                result["rules_passed"]
                and not (result.get("judge") and result["judge"].get("critical_failure"))
                and not (result["judge_required"] and not result.get("judge"))
            )
            # Per-turn actual outputs remain in the report; this duplicate is not needed.
            result.pop("final_response", None)
            results.append(result)

    now = datetime.now(UTC)
    report = {
        "metadata": {
            "created_at": now.isoformat(),
            "dataset": dataset.dataset,
            "dataset_version": dataset.version,
            "dataset_status": dataset.status,
            "fixture_version": manifest["version"],
            "lane": args.lane,
            "sut_model": (args.sut_model if gemini else settings.llm_model)
            if args.lane == "quality"
            else "offline-heuristic",
            "sut_provider": args.sut_provider if args.lane == "quality" else "offline",
            "judge_model": os.getenv("EVAL_JUDGE_MODEL", "gemini-3.5-flash-lite")
            if args.judge
            else None,
            "git_commit": _git_commit(),
            "source_sha256": source_hash,
            "source_changed_during_run": source_hash != _source_hash(),
            "prompt_refs": prompt_refs,
            "prompt_artifacts": prompt_artifacts,
            "provider_mode": "frozen mock travel data",
            "evaluation_date": dataset.evaluation_date.isoformat(),
            "dataset_sha256": dataset_hash,
            "fixture_sha256": manifest["sha256"],
            "case_ids": [case.id for case in cases],
            "planner_version": args.planner_version or int(_prompt_refs()["itinerary_planner"]),
            "judge_cache": not args.no_judge_cache,
            "rubric_version": "travel-quality-v1" if args.judge else None,
            "scope": "synthetic offline provider benchmark; not live-provider validation",
            "negative_control": args.inject_fault,
            "gemini_api_calls": api_budget.calls,
            "max_api_calls": args.max_model_calls,
        },
        "cases": results,
    }
    report["summary"] = aggregate(results)
    stem = (
        args.output
        or REPO_ROOT / "evals" / "reports" / f"{now.strftime('%Y%m%dT%H%M%SZ')}_{args.lane}"
    )
    json_path, md_path = write_report(report, stem)
    if args.append_history:
        history_path = REPO_ROOT / "evals" / "reports" / "history.jsonl"
        with history_path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {"metadata": report["metadata"], "summary": report["summary"]},
                    ensure_ascii=False,
                )
                + "\n"
            )
    print(f"JSON: {json_path}")
    print(f"Markdown: {md_path}")
    print(f"Pass rate: {report['summary']['overall']['pass_rate']:.1%}")
    # The runner always preserves evidence. Release policy belongs to evals.gate.
    return 0


if __name__ == "__main__":
    sys.exit(main())
