#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Merges a generated upstream rule file with a tracked overlay.

The generated file comes from `dat_to_rules.py`; the overlay is a tracked
`rules/<kind>-<tag>.extra.rules`. Both sides are Canonical Rule Source (CRS v3,
ADR-0045): an optional frontmatter block carries the set name, and every other
non-comment line is a rule.

The output has exactly one frontmatter block, preserves comments for auditability,
and removes duplicate rule lines. The compiler still performs the real
normalization; this script only makes the audit copy readable.

`merge_lines` is also imported by `make_rules.py`, so the overlay merge and the
ad-hoc source merge cannot diverge.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FRONTMATTER_DELIMITER = "---"


def read_lines(path: Path) -> list[str]:
    if not path.is_file():
        raise SystemExit(f"error: rule file not found: {path}")
    return path.read_text(encoding="utf-8").splitlines()


def split_frontmatter(lines: list[str]) -> tuple[str, list[str]]:
    """Returns `(name, body)` for CRS v3 frontmatter.

    A legacy leading `name:` line is accepted and removed so an old tracked
    overlay does not silently become a rule. Any other text before the first
    rule is preserved in `body`.
    """
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            index += 1
            continue
        break

    if index < len(lines) and lines[index].strip() == FRONTMATTER_DELIMITER:
        index += 1
        name = ""
        closed = False
        while index < len(lines):
            stripped = lines[index].strip()
            index += 1
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue
            if stripped == FRONTMATTER_DELIMITER:
                closed = True
                break
            key, separator, value = stripped.partition(":")
            if not separator:
                raise SystemExit(
                    "error: invalid frontmatter line; expected 'key: value': "
                    f"{stripped!r}"
                )
            if key.strip() != "name":
                raise SystemExit(
                    f"error: unknown frontmatter key {key.strip()!r}; only 'name' is supported"
                )
            name = value.strip()
        if not closed:
            raise SystemExit("error: unclosed frontmatter (missing closing '---')")
        return name, lines[index:]

    # Legacy CRS v2 files carried `name:` as a bare first line. Strip it so it
    # cannot reach the v3 parser, which rejects it with an ADR-0045 error.
    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("name:"):
            return stripped.split(":", 1)[1].strip(), lines[line_index + 1 :]
    return "", lines


def header_name(lines: list[str]) -> str:
    return split_frontmatter(lines)[0]


def is_rule(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#") and not stripped.startswith("//")


def merge_lines(
    base_label: str,
    base_lines: list[str],
    overlays: list[tuple[str, list[str]]],
    name: str,
) -> str:
    """Returns one CRS v3 rule file: `base_lines` then each `(label, lines)` overlay."""
    if not name:
        raise SystemExit("error: the merged rule set needs a name")

    output: list[str] = [
        FRONTMATTER_DELIMITER,
        f"name: {name}",
        FRONTMATTER_DELIMITER,
        "",
    ]
    seen: set[str] = set()

    for label, lines in [(base_label, base_lines), *overlays]:
        _source_name, body = split_frontmatter(lines)
        output.append(f"# --- {label} ---")
        for line in body:
            stripped = line.strip()
            if stripped.startswith("name:"):
                # A legacy header may appear after comments; split_frontmatter
                # already removed the first one, so drop any stray duplicate.
                continue
            if is_rule(line):
                if stripped in seen:
                    continue
                seen.add(stripped)
            output.append(line)

    return "\n".join(output).rstrip() + "\n"


def merge_files(base: Path, overlay: Path, output: Path, name: str | None = None) -> None:
    base_lines = read_lines(base)
    overlay_lines = read_lines(overlay)
    resolved_name = (
        name
        or header_name(base_lines)
        or header_name(overlay_lines)
        or output.stem
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        merge_lines(
            f"base: {base.name}",
            base_lines,
            [(f"overlay: {overlay.name}", overlay_lines)],
            resolved_name,
        ),
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path, help="generated upstream rules")
    parser.add_argument("--overlay", required=True, type=Path, help="tracked overlay rules")
    parser.add_argument("--output", required=True, type=Path, help="merged rules to write")
    parser.add_argument("--name", help="override the rule set name")
    args = parser.parse_args()

    merge_files(args.base, args.overlay, args.output, args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
