#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Writes dist/manifest.json from the artifacts `daer-drb` just produced.

Records per-artifact hashes (`sha256` and `content_sha256` from `daer-drb inspect`),
counts, and upstream source provenance from `.cache/raw/sources.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

FIELD = re.compile(r"^  ([a-z0-9 ]+?):\s+(.*)$")

INT_FIELDS = {
    "v4 intervals": "v4_intervals",
    "v6 intervals": "v6_intervals",
    "domain patterns": "domain_patterns",
}


def inspect(compiler: Path, artifact: Path) -> dict[str, object]:
    result = subprocess.run(
        [str(compiler), "inspect", str(artifact)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"error: {compiler} inspect rejected {artifact}:\n{result.stderr.strip()}"
        )

    fields: dict[str, object] = {}
    for line in result.stdout.splitlines():
        match = FIELD.match(line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if key in INT_FIELDS:
            fields[INT_FIELDS[key]] = int(value)
        elif key in ("name", "sha256"):
            fields[key] = value

    for required in ("name", "sha256"):
        if required not in fields:
            raise SystemExit(
                f"error: {compiler} inspect gave no {required!r} for {artifact}.\n"
                f"--- stdout ---\n{result.stdout}"
            )
    return fields


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_previous(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        entry["file"]: entry.get("content_sha256", "")
        for entry in previous.get("artifacts", [])
        if isinstance(entry, dict) and "file" in entry
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", required=True, type=Path, help="artifacts directory")
    parser.add_argument("--compiler", required=True, type=Path, help="daer-drb binary")
    parser.add_argument(
        "--sources-json",
        type=Path,
        default=None,
        help="path to .cache/raw/sources.json produced by Stage 1 fetch.py",
    )
    args = parser.parse_args()

    dist: Path = args.dist
    artifacts = sorted(dist.glob("*.drb"))
    if not artifacts:
        raise SystemExit(f"error: no .drb artifacts in {dist}")

    manifest_path = dist / "manifest.json"
    previous = load_previous(manifest_path)

    entries = []
    changed: list[str] = []
    for artifact in artifacts:
        summary = inspect(args.compiler, artifact)
        entry = {
            "file": artifact.name,
            "name": summary["name"],
            "sha256": file_sha256(artifact),
            "content_sha256": summary["sha256"],
            "size": artifact.stat().st_size,
            **{canonical: summary.get(canonical, 0) for canonical in INT_FIELDS.values()},
        }
        entries.append(entry)
        if previous.get(artifact.name) != entry["content_sha256"]:
            changed.append(artifact.name)

    version = subprocess.run(
        [str(args.compiler), "--version"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()

    sources: list[dict[str, object]] = []
    if args.sources_json is not None:
        if not args.sources_json.is_file():
            raise SystemExit(f"error: sources metadata not found: {args.sources_json}")
        raw_sources = json.loads(args.sources_json.read_text(encoding="utf-8"))
        if isinstance(raw_sources, list):
            sources = sorted(raw_sources, key=lambda item: str(item.get("name", "")))

    pipeline = {
        key: value
        for key, value in {
            "repository": os.environ.get("GITHUB_REPOSITORY"),
            "commit": os.environ.get("GITHUB_SHA"),
            "run_id": os.environ.get("GITHUB_RUN_ID"),
            "compiler_ref": os.environ.get("DAER_REF"),
        }.items()
        if value
    }

    manifest = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_by": version or None,
        "artifact_count": len(entries),
        "sources": sources,
        "artifacts": entries,
    }
    if pipeline:
        manifest["pipeline"] = pipeline
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {manifest_path} ({len(entries)} artifacts).")
    if previous:
        unchanged = len(entries) - len(changed)
        print(f"Content changed since previous manifest: {len(changed)} (unchanged: {unchanged})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
