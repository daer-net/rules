# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for dnsmasq domain lists (e.g. felixonmars/dnsmasq-china-list).

Parses `server=/domain/<dns>` and `address=/domain/<ip>` into CRS v3 suffix rules.
"""

from __future__ import annotations

from pathlib import Path

from adapters import normalize_domain


def extract(path: Path) -> list[str]:
    rules: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith(("server=/", "address=/")):
            parts = line.split("/")
            if len(parts) >= 3:
                dom = normalize_domain(parts[1])
                if dom:
                    rules.append(dom)
    return rules
