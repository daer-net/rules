#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Single source of truth for resolving config/sources.toml and config/sets/*.toml.

Validates:
  - strict schema (no unknown keys, no unused sources)
  - three-tier taxonomy naming (`geo-*`, `adblock*`, `svc-*`)
  - kind purity (`domain` or `ip`)
  - existence of all referenced local rule files
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, NoReturn

CATEGORIES = ("geo", "adblock", "service")
CATEGORY_PREFIXES = {
    "geo": ("geo-",),
    "adblock": ("adblock",),
    "service": ("svc-",),
}
ADAPTERS = {"v2fly", "dnsmasq", "cidr", "adblock", "json_ip"}
JSON_IP_SCHEMAS = {"google", "fastly", "ipverse"}
KINDS = {"domain", "ip"}

SOURCE_KEYS = {"adapter", "url", "file", "schema"}
SET_KEYS = {"kind", "sources", "must_match", "must_not_match", "max_drop_ratio"}
INPUT_KEYS = {"source", "file", "select", "mode"}


def fail(message: str) -> NoReturn:
    raise SystemExit(f"error: {message}")


@dataclass(frozen=True)
class SourceSpec:
    name: str
    adapter: str
    url: str
    file: str
    schema: str | None = None


@dataclass(frozen=True)
class InputSpec:
    source: str | None = None
    file: str | None = None
    select: str | None = None
    mode: str | None = None


@dataclass(frozen=True)
class SetSpec:
    name: str
    category: str
    kind: str
    sources: list[InputSpec]
    must_match: list[str] = field(default_factory=list)
    must_not_match: list[str] = field(default_factory=list)
    max_drop_ratio: float = 0.50

    @property
    def artifact(self) -> str:
        return f"{self.name}.drb"


@dataclass(frozen=True)
class BuildPlan:
    sources: dict[str, SourceSpec]
    sets: list[SetSpec]


def _load_toml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        fail(f"config file not found: {path}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        fail(f"{path}: {exc}")
    if not isinstance(data, dict):
        fail(f"{path}: expected TOML table")
    return data


def _require_str(mapping: dict[str, Any], key: str, where: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        fail(f"{where}: `{key}` must be a non-empty string")
    return val.strip()


def _optional_str_list(mapping: dict[str, Any], key: str, where: str) -> list[str]:
    if key not in mapping:
        return []
    val = mapping[key]
    if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
        fail(f"{where}: `{key}` must be a list of non-empty strings")
    return [x.strip() for x in val]


def load_plan(root: Path) -> BuildPlan:
    root = root.resolve()
    sources_path = root / "config" / "sources.toml"
    raw_sources = _load_toml(sources_path)
    unknown_top = set(raw_sources) - {"sources"}
    if unknown_top:
        fail(f"{sources_path}: unknown top-level key(s): {', '.join(sorted(unknown_top))}")

    sources_table = raw_sources.get("sources")
    if not isinstance(sources_table, dict) or not sources_table:
        fail(f"{sources_path}: `sources` table must be non-empty")

    sources: dict[str, SourceSpec] = {}
    seen_files: set[str] = set()
    for name, entry in sources_table.items():
        where = f"{sources_path}: sources.{name}"
        if not isinstance(entry, dict):
            fail(f"{where} must be a table")
        unknown = set(entry) - SOURCE_KEYS
        if unknown:
            fail(f"{where}: unknown key(s): {', '.join(sorted(unknown))}")
        adapter = _require_str(entry, "adapter", where)
        if adapter not in ADAPTERS:
            fail(f"{where}: unknown adapter {adapter!r}")
        url = _require_str(entry, "url", where)
        filename = _require_str(entry, "file", where)
        if "/" in filename or "\\" in filename:
            fail(f"{where}: `file` must be a flat filename, got {filename!r}")
        if filename in seen_files:
            fail(f"{where}: duplicate cache filename {filename!r}")
        seen_files.add(filename)

        schema = entry.get("schema")
        if adapter == "json_ip":
            if not isinstance(schema, str) or schema not in JSON_IP_SCHEMAS:
                fail(
                    f"{where}: json_ip adapter requires `schema` in {sorted(JSON_IP_SCHEMAS)}"
                )
        elif schema is not None:
            fail(f"{where}: `schema` is only valid for adapter = 'json_ip'")

        sources[name] = SourceSpec(
            name=name,
            adapter=adapter,
            url=url,
            file=filename,
            schema=schema,
        )

    sets: list[SetSpec] = []
    seen_set_names: set[str] = set()
    referenced_sources: set[str] = set()

    for category in CATEGORIES:
        set_path = root / "config" / "sets" / f"{category}.toml"
        raw_sets = _load_toml(set_path)
        unknown_top = set(raw_sets) - {"sets"}
        if unknown_top:
            fail(f"{set_path}: unknown top-level key(s): {', '.join(sorted(unknown_top))}")
        sets_table = raw_sets.get("sets")
        if not isinstance(sets_table, dict) or not sets_table:
            fail(f"{set_path}: `sets` table must be non-empty")

        prefixes = CATEGORY_PREFIXES[category]
        for name, entry in sets_table.items():
            where = f"{set_path}: sets.{name}"
            if name in seen_set_names:
                fail(f"{where}: duplicate set name {name!r}")
            if not any(name == p or name.startswith(p) for p in prefixes):
                fail(
                    f"{where}: set name {name!r} in category {category!r} must start with {prefixes}"
                )
            if not isinstance(entry, dict):
                fail(f"{where} must be a table")
            unknown = set(entry) - SET_KEYS
            if unknown:
                fail(f"{where}: unknown key(s): {', '.join(sorted(unknown))}")

            kind = _require_str(entry, "kind", where)
            if kind not in KINDS:
                fail(f"{where}: `kind` must be one of {sorted(KINDS)}, got {kind!r}")

            raw_inputs = entry.get("sources")
            if not isinstance(raw_inputs, list) or not raw_inputs:
                fail(f"{where}: `sources` must be a non-empty list")

            inputs: list[InputSpec] = []
            for idx, item in enumerate(raw_inputs):
                iwhere = f"{where}.sources[{idx}]"
                if not isinstance(item, dict):
                    fail(f"{iwhere} must be a table")
                unknown_i = set(item) - INPUT_KEYS
                if unknown_i:
                    fail(f"{iwhere}: unknown key(s): {', '.join(sorted(unknown_i))}")

                src = item.get("source")
                local_file = item.get("file")
                if bool(src) == bool(local_file):
                    fail(f"{iwhere}: specify exactly one of `source` or `file`")

                select = item.get("select")
                mode = item.get("mode")

                if src is not None:
                    if not isinstance(src, str) or src not in sources:
                        fail(f"{iwhere}: unknown source {src!r} (not in config/sources.toml)")
                    referenced_sources.add(src)
                    adapter = sources[src].adapter
                    if adapter == "v2fly":
                        if not isinstance(select, str) or not select.strip():
                            fail(f"{iwhere}: v2fly source requires non-empty `select`")
                    elif select is not None:
                        fail(f"{iwhere}: `select` is only valid for v2fly sources")

                    if adapter == "adblock":
                        if mode not in {"block", "allow"}:
                            fail(f"{iwhere}: adblock source requires `mode` = 'block' or 'allow'")
                    elif mode is not None:
                        fail(f"{iwhere}: `mode` is only valid for adblock sources")

                    inputs.append(InputSpec(source=src, select=select, mode=mode))
                else:
                    if not isinstance(local_file, str) or not local_file.strip():
                        fail(f"{iwhere}: `file` must be a non-empty string")
                    if select is not None or mode is not None:
                        fail(f"{iwhere}: `select`/`mode` are not valid with `file`")
                    resolved = (root / local_file).resolve()
                    if not resolved.is_file():
                        fail(f"{iwhere}: local rule file not found: {resolved}")
                    inputs.append(InputSpec(file=local_file))

            max_drop = entry.get("max_drop_ratio", 0.50)
            if not isinstance(max_drop, (int, float)) or not (0.0 < float(max_drop) <= 1.0):
                fail(f"{where}: `max_drop_ratio` must be in (0, 1], got {max_drop!r}")

            sets.append(
                SetSpec(
                    name=name,
                    category=category,
                    kind=kind,
                    sources=inputs,
                    must_match=_optional_str_list(entry, "must_match", where),
                    must_not_match=_optional_str_list(entry, "must_not_match", where),
                    max_drop_ratio=float(max_drop),
                )
            )
            seen_set_names.add(name)

    unused = sorted(set(sources) - referenced_sources)
    if unused:
        fail(f"{sources_path}: unused source(s): {', '.join(unused)}")

    return BuildPlan(sources=sources, sets=sets)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root",
    )
    parser.add_argument("--json", action="store_true", help="emit resolved plan as JSON")
    args = parser.parse_args()

    plan = load_plan(args.root)
    if args.json:
        payload = {
            "sources": {k: asdict(v) for k, v in plan.sources.items()},
            "sets": [asdict(s) for s in plan.sets],
        }
        print(json.dumps(payload, indent=2))
    else:
        for s in plan.sets:
            print(f"{s.category}\t{s.kind}\t{s.name}\t{s.artifact}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
