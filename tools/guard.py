#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Stage 3 Drift & Regression Guards (ADR-0001).

Enforces two automated safety gates before any release is published:
  1. Canary assertions: runs `daer-drb test` for every `must_match` and
     `must_not_match` probe declared in `config/sets/*.toml`.
  2. Volume-drop guard: compares compiled rule counts in `dist/manifest.json`
     against the previous release manifest and aborts if any set dropped by
     more than its allowed `max_drop_ratio` (default 50%).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from plan import load_plan


def run_canaries(root: Path, dist_dir: Path, compiler: Path) -> int:
    plan = load_plan(root)
    failures = 0
    total_probes = 0

    for set_spec in plan.sets:
        artifact = dist_dir / set_spec.artifact
        if not artifact.is_file():
            print(f"error: artifact missing for canary check: {artifact}", file=sys.stderr)
            failures += 1
            continue

        for probe in set_spec.must_match:
            total_probes += 1
            res = subprocess.run(
                [str(compiler), "test", str(artifact), probe],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                print(
                    f"FAIL [must_match]     {set_spec.name}: expected {probe!r} to match",
                    file=sys.stderr,
                )
                failures += 1

        for probe in set_spec.must_not_match:
            total_probes += 1
            res = subprocess.run(
                [str(compiler), "test", str(artifact), probe],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                print(
                    f"FAIL [must_not_match] {set_spec.name}: expected {probe!r} NOT to match",
                    file=sys.stderr,
                )
                failures += 1

    if failures:
        print(f"error: {failures} canary probe(s) failed out of {total_probes}.", file=sys.stderr)
        return 1
    print(f"Canary guard passed: {total_probes} probe(s) across {len(plan.sets)} set(s).")
    return 0


def _artifact_counts(manifest: dict[str, object]) -> dict[str, int]:
    counts: dict[str, int] = {}
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        return counts
    for entry in artifacts:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str):
            continue
        total = (
            int(entry.get("v4_intervals", 0))
            + int(entry.get("v6_intervals", 0))
            + int(entry.get("domain_patterns", 0))
        )
        counts[name] = total
    return counts


def _fetch_manifest(url: str) -> dict[str, object] | None:
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.load(resp)
            return data if isinstance(data, dict) else None
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        print(f"warning: cannot fetch previous manifest ({err}); skipping drop guard", file=sys.stderr)
        return None
    except (OSError, ValueError, urllib.error.URLError) as err:
        print(f"warning: cannot fetch previous manifest ({err}); skipping drop guard", file=sys.stderr)
        return None


def run_volume_guard(
    root: Path,
    manifest_path: Path,
    previous_file: Path | None,
    previous_url: str | None,
) -> int:
    previous: dict[str, object] | None = None
    if previous_file is not None:
        if previous_file.is_file():
            previous = json.loads(previous_file.read_text(encoding="utf-8"))
    elif previous_url:
        previous = _fetch_manifest(previous_url)

    if previous is None:
        print("Volume-drop guard: no previous manifest available; skipping comparison.")
        return 0

    current = json.loads(manifest_path.read_text(encoding="utf-8"))
    prev_counts = _artifact_counts(previous)
    curr_counts = _artifact_counts(current)
    plan = load_plan(root)
    ratios = {s.name: s.max_drop_ratio for s in plan.sets}

    failures = 0
    checked = 0
    for name, curr in sorted(curr_counts.items()):
        prev = prev_counts.get(name)
        if prev is None or prev == 0:
            continue
        checked += 1
        max_drop = ratios.get(name, 0.50)
        drop_ratio = (prev - curr) / prev
        if drop_ratio > max_drop:
            print(
                f"FAIL [volume_drop] {name}: dropped from {prev} to {curr} "
                f"(-{drop_ratio:.1%}, limit -{max_drop:.0%})",
                file=sys.stderr,
            )
            failures += 1

    if failures:
        print(
            f"error: {failures} artifact(s) breached the volume-drop guard.",
            file=sys.stderr,
        )
        return 1
    print(f"Volume-drop guard passed: {checked} artifact(s) compared against previous release.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root",
    )
    parser.add_argument("--dist", type=Path, default=None, help="dist directory")
    parser.add_argument("--compiler", required=True, type=Path, help="daer-drb binary")
    parser.add_argument(
        "--previous-manifest",
        type=Path,
        default=None,
        help="local previous manifest.json for volume-drop guard",
    )
    parser.add_argument(
        "--previous-url",
        default="",
        help="URL of previous release manifest.json for volume-drop guard",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    dist_dir = (args.dist or root / "dist").resolve()

    rc = run_canaries(root, dist_dir, args.compiler)
    if rc != 0:
        return rc

    manifest_path = dist_dir / "manifest.json"
    if manifest_path.is_file() and (args.previous_manifest or args.previous_url):
        return run_volume_guard(
            root, manifest_path, args.previous_manifest, args.previous_url or None
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
