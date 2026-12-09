#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Stage 2 (Normalize): Convert raw upstream sources and local rules into CRS v3.

Runs completely offline against `.cache/raw/` and `rules/`, enforces strict
IP/domain kind purity (daer ADR-0036), performs line-level deduplication, and
writes one reviewable `dist/rules/<set>.rules` file per declared set.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from adapters import adblock, cidr, dnsmasq, json_ip, local, v2fly
from plan import InputSpec, SetSpec, SourceSpec, load_plan

IP_ADAPTERS = {"cidr", "json_ip"}
DOMAIN_ADAPTERS = {"v2fly", "dnsmasq", "adblock"}


def extract_input(
    root: Path,
    raw_dir: Path,
    sources: dict[str, SourceSpec],
    spec: InputSpec,
    kind: str,
    v2fly_cache: dict[Path, v2fly.V2FlyArchive],
) -> tuple[str, list[str]]:
    if spec.file is not None:
        path = (root / spec.file).resolve()
        return f"local:{spec.file}", local.extract(path, kind)

    assert spec.source is not None
    src = sources[spec.source]
    raw_path = raw_dir / src.file
    if not raw_path.is_file():
        raise SystemExit(
            f"error: cached raw source missing: {raw_path} (run Stage 1 fetch.py first)"
        )

    if kind == "ip" and src.adapter not in IP_ADAPTERS:
        raise SystemExit(
            f"error: IP set cannot consume domain adapter {src.adapter!r} ({src.name})"
        )
    if kind == "domain" and src.adapter not in DOMAIN_ADAPTERS:
        raise SystemExit(
            f"error: domain set cannot consume IP adapter {src.adapter!r} ({src.name})"
        )

    if src.adapter == "v2fly":
        assert spec.select is not None
        archive = v2fly_cache.get(raw_path)
        if archive is None:
            archive = v2fly.V2FlyArchive(raw_path)
            v2fly_cache[raw_path] = archive
        return f"v2fly:{spec.select}", archive.extract(spec.select)

    if src.adapter == "dnsmasq":
        return f"dnsmasq:{src.name}", dnsmasq.extract(raw_path)

    if src.adapter == "adblock":
        assert spec.mode is not None
        return f"adblock:{src.name}({spec.mode})", adblock.extract(raw_path, spec.mode)

    if src.adapter == "cidr":
        return f"cidr:{src.name}", cidr.extract(raw_path)

    if src.adapter == "json_ip":
        assert src.schema is not None
        return f"json_ip:{src.name}", json_ip.extract(raw_path, src.schema)

    raise SystemExit(f"error: unhandled adapter {src.adapter!r}")


def normalize_set(
    root: Path,
    raw_dir: Path,
    out_dir: Path,
    sources: dict[str, SourceSpec],
    set_spec: SetSpec,
    v2fly_cache: dict[Path, v2fly.V2FlyArchive],
) -> int:
    seen: set[str] = set()
    lines: list[str] = [
        "---",
        f"name: {set_spec.name}",
        "---",
        "",
    ]
    raw_total = 0
    kept_total = 0

    for input_spec in set_spec.sources:
        label, extracted = extract_input(
            root, raw_dir, sources, input_spec, set_spec.kind, v2fly_cache
        )
        raw_total += len(extracted)
        unique_from_source: list[str] = []
        for rule in extracted:
            if rule not in seen:
                seen.add(rule)
                unique_from_source.append(rule)
        kept_total += len(unique_from_source)
        lines.append(f"# --- {label} ({len(unique_from_source)}/{len(extracted)}) ---")
        lines.extend(unique_from_source)
        lines.append("")

    if kept_total == 0:
        raise SystemExit(f"error: set {set_spec.name!r} normalized to 0 rules")

    out_path = out_dir / f"{set_spec.name}.rules"
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(
        f"Normalized {set_spec.name:24s} [{set_spec.category:7s}/{set_spec.kind:6s}] "
        f"{kept_total:7d} rules (raw {raw_total})"
    )
    return kept_total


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
        help="cached raw upstream directory (default: <root>/.cache/raw)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="output directory for CRS v3 .rules files (default: <root>/dist/rules)",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    raw_dir = (args.raw_dir or root / ".cache" / "raw").resolve()
    out_dir = (args.out_dir or root / "dist" / "rules").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    for old in out_dir.glob("*.rules"):
        old.unlink()

    plan = load_plan(root)
    v2fly_cache: dict[Path, v2fly.V2FlyArchive] = {}

    for set_spec in plan.sets:
        normalize_set(root, raw_dir, out_dir, plan.sources, set_spec, v2fly_cache)

    print(f"Stage 2 complete: {len(plan.sets)} rule file(s) written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
