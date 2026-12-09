# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for plain-text IP/CIDR lists (china-operator-ip, Telegram, Cloudflare)."""

from __future__ import annotations

from pathlib import Path

from adapters import normalize_ip


def extract(path: Path) -> list[str]:
    rules: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        token = line.split()[0]
        norm = normalize_ip(token)
        if norm:
            rules.append(norm)
    return rules
