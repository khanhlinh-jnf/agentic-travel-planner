"""Compare planner versions on identical cases; report slice regressions explicitly."""

import argparse
import json
from pathlib import Path

from evals.gate import compatibility_failures


def compare_reports(before: dict, after: dict) -> str:
    errors = compatibility_failures(after, before)
    if errors:
        raise ValueError("Cannot compare: " + "; ".join(errors))
    lines = [
        "# Prompt comparison",
        "",
        f"Planner v{before['metadata']['planner_version']} → "
        f"v{after['metadata']['planner_version']}",
        "",
    ]
    if before["metadata"]["lane"] == "deterministic":
        lines += [
            "Offline heuristics do not execute prompt text. These results verify workflow "
            "stability; they do not establish which prompt is better.",
            "",
        ]
    lines += [
        "| Slice | Pass before | Pass after | Judge before | Judge after |",
        "|---|---:|---:|---:|---:|",
    ]
    for key in ["overall", *before["summary"]["by_slice"]]:
        left = (
            before["summary"]["overall"] if key == "overall" else before["summary"]["by_slice"][key]
        )
        right = (
            after["summary"]["overall"]
            if key == "overall"
            else after["summary"]["by_slice"].get(key)
        )
        if not right:
            raise ValueError(f"Missing candidate slice: {key}")
        lj, rj = left.get("judge_mean"), right.get("judge_mean")
        lines.append(
            f"| {key} | {left['pass_rate']:.1%} | {right['pass_rate']:.1%} | "
            f"{lj if lj is not None else '-'} | {rj if rj is not None else '-'} |"
        )
    old_failed = set(before["summary"]["failed_case_ids"])
    new_failed = set(after["summary"]["failed_case_ids"])
    lines += [
        "",
        f"New failures: {sorted(new_failed - old_failed)}",
        f"Recovered cases: {sorted(old_failed - new_failed)}",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare_reports(
        json.loads(args.before.read_text(encoding="utf-8")),
        json.loads(args.after.read_text(encoding="utf-8")),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
