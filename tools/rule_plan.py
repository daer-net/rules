#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Resolves the source mode for every declared tag.

Reads `config/geosite-tags.txt`, `config/geoip-tags.txt` and `config/rules.toml`,
then emits one tab-separated line per artifact:

    kind<TAB>tag<TAB>mode<TAB>source

`mode` is `upstream`, `overlay` or `authored`. `source` is an absolute path for
`overlay`/`authored` and empty for `upstream`.

This is the only place that decides whether a rule set comes from upstream, a
tracked overlay, or a fully tracked file. `build.sh` consumes the plan; it does
not duplicate that policy.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NoReturn

try:
    import tomllib
except ModuleNotFoundError as error:  # pragma: no cover - runtime guard
    raise SystemExit(
        "error: Python 3.11+ is required for tomllib; run this with the CI Python"
    ) from error

MODES = {"upstream", "overlay", "authored"}
KINDS = ("geosite", "geoip")
ENTRY_KEYS = {"mode", "overlay", "file"}
DEFAULT_KEYS = {"mode"}


def fail(message: str) -> NoReturn:
    raise SystemExit(f"error: {message}")


def read_tags(path: Path) -> list[str]:
    if not path.is_file():
        fail(f"tag list not found: {path}")
    tags: list[str] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if any(character.isspace() for character in line):
            fail(f"{path}:{line_number}: a tag cannot contain whitespace: {line!r}")
        tags.append(line)
    duplicates = sorted({tag for tag in tags if tags.count(tag) > 1})
    if duplicates:
        fail(f"{path}: duplicate tag(s): {', '.join(duplicates)}")
    if not tags:
        fail(f"{path}: no tags declared")
    return tags


def load_config(path: Path) -> dict[str, object]:
    if not path.is_file():
        fail(f"source policy not found: {path}")
    try:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        fail(f"{path}: {error}")
    if not isinstance(parsed, dict):
        fail(f"{path}: expected a TOML table")
    unknown = set(parsed) - {"defaults", "rules"}
    if unknown:
        fail(f"{path}: unknown top-level key(s): {', '.join(sorted(unknown))}")
    return parsed


def path_from(root: Path, configured: object, default: str, where: str) -> Path:
    if configured is None:
        path = root / default
    elif isinstance(configured, str) and configured.strip():
        path = root / configured.strip()
    else:
        fail(f"{where}: expected a non-empty path string")
    path = path.resolve()
    if not path.is_file():
        fail(f"{where}: tracked rule file not found: {path}")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root (default: the parent of tools/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="source policy file (default: <root>/config/rules.toml)",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    config_path = (args.config or root / "config" / "rules.toml").resolve()
    config = load_config(config_path)

    defaults = config.get("defaults", {})
    if not isinstance(defaults, dict):
        fail(f"{config_path}: `defaults` must be a table")
    unknown_defaults = set(defaults) - DEFAULT_KEYS
    if unknown_defaults:
        fail(
            f"{config_path}: unknown `defaults` key(s): "
            f"{', '.join(sorted(unknown_defaults))}"
        )
    default_mode = defaults.get("mode", "upstream")
    if default_mode not in MODES:
        fail(
            f"{config_path}: defaults.mode must be one of "
            f"{', '.join(sorted(MODES))}; got {default_mode!r}"
        )

    rule_config = config.get("rules", {})
    if not isinstance(rule_config, dict):
        fail(f"{config_path}: `rules` must be a table")
    unknown_kinds = set(rule_config) - set(KINDS)
    if unknown_kinds:
        fail(
            f"{config_path}: unknown rule kind(s): "
            f"{', '.join(sorted(unknown_kinds))}"
        )

    seen: set[tuple[str, str]] = set()
    emitted = 0
    for kind in KINDS:
        tags = read_tags(root / "config" / f"{kind}-tags.txt")
        kind_config = rule_config.get(kind, {})
        if not isinstance(kind_config, dict):
            fail(f"{config_path}: rules.{kind} must be a table")
        for tag in tags:
            where = f"{config_path}: rules.{kind}.{tag}"
            entry = kind_config.get(tag, {})
            if not isinstance(entry, dict):
                fail(f"{where} must be a table")
            unknown_keys = set(entry) - ENTRY_KEYS
            if unknown_keys:
                fail(f"{where}: unknown key(s): {', '.join(sorted(unknown_keys))}")

            mode = entry.get("mode", default_mode)
            if mode not in MODES:
                fail(
                    f"{where}: mode must be one of "
                    f"{', '.join(sorted(MODES))}; got {mode!r}"
                )

            source = ""
            if mode == "authored":
                if "overlay" in entry:
                    fail(f"{where}: `overlay` is only valid for mode = \"overlay\"")
                source = str(
                    path_from(
                        root,
                        entry.get("file"),
                        f"rules/{kind}-{tag}.rules",
                        where,
                    )
                )
            elif mode == "overlay":
                if "file" in entry:
                    fail(f"{where}: `file` is only valid for mode = \"authored\"")
                source = str(
                    path_from(
                        root,
                        entry.get("overlay"),
                        f"rules/{kind}-{tag}.extra.rules",
                        where,
                    )
                )
            else:
                if "file" in entry or "overlay" in entry:
                    fail(
                        f"{where}: `file`/`overlay` are only valid for authored/overlay modes"
                    )

            print(
                "\t".join([kind, tag, str(mode), source])
            )
            seen.add((kind, tag))
            emitted += 1

    for kind, entries in rule_config.items():
        if not isinstance(entries, dict):
            fail(f"{config_path}: rules.{kind} must be a table")
        for tag in entries:
            if (kind, tag) not in seen:
                fail(
                    f"{config_path}: rules.{kind}.{tag} is not declared in "
                    f"config/{kind}-tags.txt"
                )

    if emitted == 0:
        fail("no tags were declared in config/*-tags.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
