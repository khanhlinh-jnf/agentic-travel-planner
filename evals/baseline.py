"""Build a versioned baseline from at least three comparable, independent reports."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, pstdev

from evals.gate import compatibility_failures, evaluate_gate


def build_baseline(reports: list[dict], tolerance: float = 0.02) -> dict:
    if len(reports) < 3:
        raise ValueError("At least three repeated runs are required")
    if not 0 <= tolerance <= 1:
        raise ValueError("tolerance must be between 0 and 1")
    first = reports[0]
    for report in reports:
        errors = compatibility_failures(report, first)
        if report["metadata"].get("source_changed_during_run"):
            errors.append("source changed during a run")
        if report["metadata"].get("prompt_artifacts") != first["metadata"].get("prompt_artifacts"):
            errors.append("prompt artifacts changed between repeats")
        if report["metadata"].get("source_sha256") != first["metadata"].get("source_sha256"):
            errors.append("source changed between repeats")
        passed, gate_errors = evaluate_gate(report)
        if not passed:
            errors += gate_errors
        if report["metadata"].get("judge_model") and report["metadata"].get("judge_cache", True):
            errors.append("Bypass judge cache when measuring variance")
        if errors:
            raise ValueError("Cannot establish baseline: " + "; ".join(errors))

    summary = json.loads(json.dumps(first["summary"]))
    noise = {}
    groups = {"overall": [r["summary"]["overall"] for r in reports]}
    groups.update(
        {
            key: [r["summary"]["by_slice"][key] for r in reports]
            for key in first["summary"]["by_slice"]
        }
    )
    observed = []
    for name, items in groups.items():
        target = summary["overall"] if name == "overall" else summary["by_slice"][name]
        noise[name] = {}
        for metric in ("pass_rate", "judge_mean"):
            values = [item[metric] for item in items if item.get(metric) is not None]
            if not values:
                continue
            target[metric] = mean(values)
            sigma = pstdev(values)
            noise[name][metric] = {"mean": mean(values), "sigma": sigma}
            observed.append(sigma / 5 if metric == "judge_mean" else sigma)
    return {
        "metadata": first["metadata"],
        "summary": summary,
        "baseline": {
            "created_at": datetime.now(UTC).isoformat(),
            "repeats": len(reports),
            "review": "agent-reviewed; human calibration pending",
            "runs": [r["metadata"]["created_at"] for r in reports],
            "noise": noise,
        },
        "gate_policy": {"drop_tolerance": max(tolerance, 3 * max(observed, default=0))},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    reports = [json.loads(p.read_text(encoding="utf-8")) for p in args.reports]
    baseline = build_baseline(reports)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Baseline: {args.output}; repeats={len(reports)}")


if __name__ == "__main__":
    main()
