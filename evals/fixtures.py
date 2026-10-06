"""Integrity checks for frozen deterministic evaluation fixtures."""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml


def validate_fixture_manifest(repo_root: Path, manifest_path: Path) -> dict:
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    for relative_path in manifest["files"]:
        target = repo_root / relative_path
        if not target.is_file():
            failures.append(f"missing: {relative_path}")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        expected = manifest["sha256"][relative_path]
        if actual != expected:
            failures.append(f"hash mismatch: {relative_path}")
    if failures:
        raise ValueError("Frozen fixture check failed: " + "; ".join(failures))
    return manifest
