import json
from collections import Counter

from app.config import settings
from benchmarks.dataset import replay
from benchmarks.runner import experiment


def test_versioned_mixed_replay_and_offline_cache_correctness():
    dataset = replay()
    manifest = json.loads(
        (settings.project_root / "benchmarks/datasets/replay_v1.manifest.json").read_text("utf-8")
    )
    assert dataset["sha256"] == manifest["sha256"]
    assert len(dataset["requests"]) == 200
    assert dataset["sha256"] == replay()["sha256"]
    assert Counter(r["kind"] for r in dataset["requests"]) == dataset["distribution"]
    report = experiment(dataset)
    none = report["scenarios"]["none"]["summary"]
    exact = report["scenarios"]["exact"]["summary"]
    semantic = report["scenarios"]["exact_semantic"]["summary"]
    assert report["actual_api_calls"] == 0 and report["actual_bill_usd"] == 0
    assert none["generation_calls"] == 200
    assert exact["exact_hits"] == 40 and exact["generation_calls"] == 160
    assert semantic["semantic_hits"] == 20 and semantic["generation_calls"] == 140
    assert semantic["generation_cost_estimate_usd"] < exact["generation_cost_estimate_usd"]
    assert all(s["summary"]["output_agreement"] == 1 for s in report["scenarios"].values())
    assert all(s["summary"]["cache_errors"] == 0 for s in report["scenarios"].values())
    assert report["scenarios"]["exact_semantic"]["semantic_audit"]["sample_size"] == 10
