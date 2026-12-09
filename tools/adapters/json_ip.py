# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for official vendor JSON IP feeds and ipverse ASN JSON files."""

from __future__ import annotations

import json
from pathlib import Path

from adapters import normalize_ip


def extract(path: Path, schema: str) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    raw_cidrs: list[str] = []

    if schema == "google":
        for item in data.get("prefixes", []):
            if "ipv4Prefix" in item:
                raw_cidrs.append(item["ipv4Prefix"])
            if "ipv6Prefix" in item:
                raw_cidrs.append(item["ipv6Prefix"])
    elif schema == "fastly":
        raw_cidrs.extend(data.get("addresses", []))
        raw_cidrs.extend(data.get("ipv6_addresses", []))
    elif schema == "ipverse":
        prefixes = data.get("prefixes", {})
        raw_cidrs.extend(prefixes.get("ipv4", []))
        raw_cidrs.extend(prefixes.get("ipv6", []))
    else:
        raise ValueError(f"unknown json_ip schema: {schema!r}")

    rules: list[str] = []
    for token in raw_cidrs:
        norm = normalize_ip(str(token))
        if norm:
            rules.append(norm)
    return rules
