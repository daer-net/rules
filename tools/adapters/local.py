# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for tracked local CRS v3 rule files under rules/."""

from __future__ import annotations

from pathlib import Path

from adapters import normalize_domain, normalize_ip

FRONTMATTER = "---"


def extract(path: Path, kind: str) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue
        break

    if index < len(lines) and lines[index].strip() == FRONTMATTER:
        index += 1
        while index < len(lines) and lines[index].strip() != FRONTMATTER:
            index += 1
        if index >= len(lines):
            raise SystemExit(f"error: {path}: unclosed frontmatter")
        index += 1

    rules: list[str] = []
    for line_no, raw in enumerate(lines[index:], start=index + 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if kind == "ip":
            norm = normalize_ip(line)
            if not norm:
                raise SystemExit(f"error: {path}:{line_no}: invalid IP rule {line!r}")
            rules.append(norm)
        else:
            if line.startswith("="):
                dom = normalize_domain(line[1:])
                if not dom:
                    raise SystemExit(f"error: {path}:{line_no}: invalid exact domain {line!r}")
                rules.append(f"={dom}")
            elif line.startswith("."):
                dom = normalize_domain(line[1:])
                if not dom:
                    raise SystemExit(f"error: {path}:{line_no}: invalid subdomain {line!r}")
                rules.append(f".{dom}")
            else:
                dom = normalize_domain(line)
                if not dom:
                    raise SystemExit(f"error: {path}:{line_no}: invalid domain {line!r}")
                rules.append(dom)
    return rules
