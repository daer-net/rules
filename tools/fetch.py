#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Stage 1 (Fetch): Download all registered upstream sources into .cache/raw/.

All network I/O is isolated here. Downloads concurrently with retries, writes
files atomically, and records `.cache/raw/sources.json` with SHA-256 and byte
sizes for manifest provenance.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from plan import SourceSpec, load_plan

USER_AGENT = "daer-net-rules/2.0 (+https://github.com/daer-net/rules)"
MAX_ATTEMPTS = 3
TIMEOUT_SECONDS = 60
MAX_WORKERS = 6


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(spec: SourceSpec, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")

    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(spec.url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
                with tmp.open("wb") as out:
                    while True:
                        chunk = response.read(1 << 18)
                        if not chunk:
                            break
                        out.write(chunk)
            if tmp.stat().st_size == 0:
                raise RuntimeError(f"downloaded empty file from {spec.url}")
            os.replace(tmp, dest)
            return
        except (OSError, urllib.error.URLError, RuntimeError) as exc:
            last_error = exc
            tmp.unlink(missing_ok=True)
            if attempt < MAX_ATTEMPTS:
                delay = 2**attempt
                print(
                    f"warning: fetch {spec.name} attempt {attempt} failed ({exc}); "
                    f"retrying in {delay}s...",
                    file=sys.stderr,
                )
                time.sleep(delay)

    raise RuntimeError(f"failed to fetch source {spec.name!r} from {spec.url}: {last_error}")


def _fetch_one(spec: SourceSpec, raw_dir: Path, offline: bool, refresh: bool) -> dict[str, object]:
    dest = raw_dir / spec.file
    if offline:
        if not dest.is_file() or dest.stat().st_size == 0:
            raise RuntimeError(f"--offline given, but cached source is missing: {dest}")
        print(f"Using cached {spec.name}: {dest.name}")
    elif refresh or not dest.is_file() or dest.stat().st_size == 0:
        print(f"Fetching {spec.name} <- {spec.url}")
        download(spec, dest)
    else:
        print(f"Using cached {spec.name}: {dest.name}")

    return {
        "name": spec.name,
        "file": spec.file,
        "url": spec.url,
        "sha256": file_sha256(dest),
        "size": dest.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=None,
        help="cache directory for raw upstream files (default: <root>/.cache/raw)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="do not download; verify all cached upstream files exist",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-download all upstream files even if already cached",
    )
    args = parser.parse_args()

    if args.offline and args.refresh:
        raise SystemExit("error: --offline and --refresh are mutually exclusive")

    root = args.root.resolve()
    raw_dir = (args.raw_dir or root / ".cache" / "raw").resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)

    plan = load_plan(root)
    specs = [plan.sources[name] for name in sorted(plan.sources)]

    records: list[dict[str, object]] = []
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        future_map = {
            pool.submit(_fetch_one, spec, raw_dir, args.offline, args.refresh): spec.name
            for spec in specs
        }
        for future in concurrent.futures.as_completed(future_map):
            try:
                records.append(future.result())
            except RuntimeError as exc:
                errors.append(str(exc))

    if errors:
        for err in sorted(errors):
            print(f"error: {err}", file=sys.stderr)
        return 1

    records.sort(key=lambda item: str(item["name"]))
    meta_path = raw_dir / "sources.json"
    meta_path.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"Stage 1 complete: {len(records)} source(s) ready in {raw_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
