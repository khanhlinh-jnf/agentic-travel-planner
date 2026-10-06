"""Repeat a suite, derive PR baseline, and verify a real workflow negative control."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from evals.aggregate import aggregate
from evals.baseline import build_baseline
from evals.gate import evaluate_gate

ROOT = Path(__file__).resolve().parent.parent


def execute(command: list[str], stem: Path) -> dict:
    stem.parent.mkdir(parents=True, exist_ok=True)
    with stem.with_suffix(".log").open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=log, check=False)
    if result.returncode:
        raise RuntimeError(f"Runner failed ({result.returncode}); see {stem.with_suffix('.log')}")
    return json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))


def pr_subset(report: dict) -> dict:
    result = json.loads(json.dumps(report))
    result["cases"] = [case for case in result["cases"] if case["pr_subset"]]
    result["summary"] = aggregate(result["cases"])
    result["metadata"]["case_ids"] = [case["id"] for case in result["cases"]]
    result["metadata"]["derived_from"] = "full suite; independent user identity per case"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", choices=["deterministic", "quality"], default="deterministic")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--planner-version", type=int, choices=[1, 2], default=1)
    parser.add_argument("--max-model-calls", type=int, default=180)
    parser.add_argument("--min-call-interval", type=float, default=6.1)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evals/reports/experiment")
    parser.add_argument("--baseline-dir", type=Path, default=ROOT / "evals/baselines")
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("At least three repeats are required")
    reports = []
    for index in range(args.repeats):
        stem = args.output_dir / f"{args.lane}_v{args.planner_version}_run{index + 1}"
        command = [
            sys.executable,
            "-m",
            "evals.runner",
            "--lane",
            args.lane,
            "--planner-version",
            str(args.planner_version),
            "--output",
            str(stem),
        ]
        if args.lane == "quality":
            command += [
                "--sut-provider",
                "gemini",
                "--judge",
                "--no-judge-cache",
                "--max-judge-calls",
                "50",
                "--max-model-calls",
                str(args.max_model_calls),
                "--min-call-interval",
                str(args.min_call_interval),
            ]
        print(f"Repeat {index + 1}/{args.repeats}: {stem.name}", flush=True)
        report = execute(command, stem)
        reports.append(report)
        print(f"Pass rate: {report['summary']['overall']['pass_rate']:.1%}", flush=True)
    baselines = {}
    args.baseline_dir.mkdir(parents=True, exist_ok=True)
    for scope, runs in (("full", reports), ("pr", [pr_subset(r) for r in reports])):
        baseline = build_baseline(runs)
        path = args.baseline_dir / f"{args.lane}_v{args.planner_version}_{scope}.json"
        path.write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        baselines[scope] = baseline
        print(f"Baseline: {path}", flush=True)
    if args.lane == "deterministic":
        stem = args.output_dir / "negative_control"
        report = execute(
            [
                sys.executable,
                "-m",
                "evals.runner",
                "--lane",
                "deterministic",
                "--planner-version",
                str(args.planner_version),
                "--inject-fault",
                "late-flight",
                "--output",
                str(stem),
            ],
            stem,
        )
        passed, failures = evaluate_gate(report, baselines["full"])
        if passed:
            raise RuntimeError("Negative control unexpectedly passed the regression gate")
        evidence = {
            "positive_gate": evaluate_gate(reports[-1], baselines["full"]),
            "negative_gate": {"passed": passed, "failures": failures},
            "regressed_case_ids": report["summary"]["failed_case_ids"],
        }
        (args.output_dir / "gate_evidence.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Negative control blocked: {report['summary']['failed_case_ids']}", flush=True)


if __name__ == "__main__":
    main()
