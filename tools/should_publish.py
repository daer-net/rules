#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Decides whether a release is needed.

The DRB payload checksum (`content_sha256`) is stable across rebuilds of the
same rules, and DRB v2 is deterministic, so the file checksum is stable too.
Comparing `content_sha256` is therefore the right test for "did the data
actually change".

Prints `true` when a release should be published and `false` when the new
manifest matches the previous one. A missing previous release counts as a
change. A network failure is reported on stderr and also counts as a change:
a transient outage must not silently suppress a release.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def fingerprint(manifest: dict[str, object]) -> dict[str, str]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        raise ValueError("manifest has no artifacts array")
    result: dict[str, str] = {}
    for entry in artifacts:
        if not isinstance(entry, dict):
            raise ValueError("manifest artifact entry is not an object")
        name = entry.get("file")
        content = entry.get("content_sha256")
        if not isinstance(name, str) or not isinstance(content, str):
            raise ValueError("manifest artifact is missing file/content_sha256")
        result[name] = content
    return result


def read_json_file(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("manifest is not a JSON object")
    return value


def fetch_json(url: str) -> dict[str, object] | None:
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            value = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    if not isinstance(value, dict):
        raise ValueError("previous manifest is not a JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument(
        "--previous",
        type=Path,
        help="previous manifest on disk; overrides --url (useful for testing)",
    )
    parser.add_argument(
        "--url",
        default="",
        help="URL of the previous release's manifest.json",
    )
    args = parser.parse_args()

    current = read_json_file(args.manifest)
    try:
        current_fingerprint = fingerprint(current)
    except ValueError as error:
        raise SystemExit(f"error: {args.manifest}: {error}") from error

    previous: dict[str, object] | None = None
    if args.previous:
        try:
            previous = read_json_file(args.previous)
        except (OSError, ValueError) as error:
            print(f"warning: cannot read previous manifest: {error}", file=sys.stderr)
    elif args.url:
        try:
            previous = fetch_json(args.url)
        except (OSError, ValueError, urllib.error.URLError) as error:
            print(f"warning: cannot fetch previous manifest: {error}", file=sys.stderr)
    else:
        raise SystemExit("error: pass --previous or --url")

    if previous is None:
        print("true")
        return 0

    try:
        previous_fingerprint = fingerprint(previous)
    except ValueError as error:
        print(f"warning: previous manifest is unusable: {error}", file=sys.stderr)
        print("true")
        return 0

    if current_fingerprint == previous_fingerprint:
        print("false")
        print(
            f"no content change across {len(current_fingerprint)} artifact(s)",
            file=sys.stderr,
        )
        return 0

    changed = sorted(
        name
        for name in current_fingerprint.keys() | previous_fingerprint.keys()
        if current_fingerprint.get(name) != previous_fingerprint.get(name)
    )
    print("true")
    print(
        f"{len(changed)} artifact(s) changed: {', '.join(changed[:10])}"
        + (" ..." if len(changed) > 10 else ""),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
