"""Aggregate case outcomes by critical slices and render portable reports."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def _stats(items: list[dict]) -> dict[str, Any]:
    total = len(items)
    passed = sum(bool(item.get("passed")) for item in items)
    judged = [item["judge"]["mean_score"] for item in items if item.get("judge")]
    return {
        "cases": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4) if total else None,
        "judge_mean": round(sum(judged) / len(judged), 3) if judged else None,
        "judged_cases": len(judged),
    }


def aggregate(cases: list[dict]) -> dict[str, Any]:
    by_slice: dict[str, list[dict]] = defaultdict(list)
    for item in cases:
        slices = item["slices"]
        for dimension in ("workflow", "difficulty", "risk", "destination", "language_style"):
            by_slice[f"{dimension}:{slices[dimension]}"].append(item)
    return {
        "overall": _stats(cases),
        "by_slice": {key: _stats(values) for key, values in sorted(by_slice.items())},
        "failed_case_ids": [item["id"] for item in cases if not item.get("passed")],
    }


def markdown_report(report: dict) -> str:
    summary = report["summary"]
    meta = report["metadata"]
    judge_mean = summary["overall"]["judge_mean"]
    judge_display = judge_mean if judge_mean is not None else "not run"
    lines = [
        "# Travel Planner Evaluation Report",
        "",
        f"- Dataset: `{meta['dataset']}@v{meta['dataset_version']}` ({meta['dataset_status']})",
        f"- Lane: `{meta['lane']}`",
        f"- Commit: `{meta.get('git_commit') or 'unknown'}`",
        f"- Cases: **{summary['overall']['cases']}**",
        f"- Case pass rate: **{summary['overall']['pass_rate']:.1%}**",
        f"- Judge mean: **{judge_display}**",
        f"- Evaluation date: `{meta.get('evaluation_date', 'unrecorded')}`",
        f"- Planner version: `{meta.get('planner_version', 'unrecorded')}`",
        f"- SUT: `{meta.get('sut_provider', 'unrecorded')}/{meta.get('sut_model', 'unrecorded')}`",
        f"- Dataset hash: `{meta.get('dataset_sha256', 'unrecorded')}`",
        "",
        "## Slice results",
        "",
        "| Slice | Cases | Pass rate | Judge mean |",
        "|---|---:|---:|---:|",
    ]
    for key, value in summary["by_slice"].items():
        pass_rate = "-" if value["pass_rate"] is None else f"{value['pass_rate']:.1%}"
        judge = "-" if value["judge_mean"] is None else f"{value['judge_mean']:.2f}"
        lines.append(f"| {key} | {value['cases']} | {pass_rate} | {judge} |")
    lines += ["", "## Failed cases", ""]
    failed = [case for case in report["cases"] if not case.get("passed")]
    if not failed:
        lines.append("None.")
    for case in failed:
        lines += [f"### {case['id']} — {case.get('title', '')}", ""]
        if case.get("error"):
            lines += [f"Error: `{case['error']}`", ""]
        if case.get("judge_error"):
            lines += [f"Judge error: `{case['judge_error']}`", ""]
        for turn in case.get("turns", []):
            failures = [rule for rule in turn["rules"] if not rule["passed"]]
            if not failures:
                continue
            lines += [f"Turn {turn['turn']} ({turn['action']}):", ""]
            lines += [f"- **{rule['name']}**: {rule.get('detail', '')}" for rule in failures]
            actual = json.dumps(turn.get("actual", {}), ensure_ascii=False, indent=2)
            lines += [
                "",
                "<details><summary>Actual output</summary>",
                "",
                "```json",
                actual,
                "```",
                "",
                "</details>",
                "",
            ]
        if case.get("judge"):
            lines += [f"Judge: {case['judge'].get('reason', '')}", ""]
    return "\n".join(lines) + "\n"


def write_report(report: dict, output_stem: Path) -> tuple[Path, Path]:
    output_stem.parent.mkdir(parents=True, exist_ok=True)
    json_path = output_stem.with_suffix(".json")
    md_path = output_stem.with_suffix(".md")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown_report(report), encoding="utf-8")
    return json_path, md_path
