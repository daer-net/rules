# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for DNS-grade AdBlock (ABP) and hosts lists.

Supported inputs:
  - ABP block:  `||example.com^` (and benign modifiers like `$important`)
  - ABP allow:  `@@||example.com^`
  - Hosts:      `0.0.0.0 example.com` / `127.0.0.1 example.com`
  - Bare host:  `example.com`

Skips browser-only syntax (CSS `##`, URL paths `/`, wildcards `*`, regexes,
and request-context modifiers like `$third-party` or `$script`).
"""

from __future__ import annotations

from pathlib import Path

from adapters import normalize_domain

ALLOWED_MODIFIERS = {"", "important", "document", "all"}


def _parse_abp_body(body: str) -> str | None:
    if "$" in body:
        body, modifiers = body.split("$", 1)
        mod_set = {m.strip().lower() for m in modifiers.split(",") if m.strip()}
        if not mod_set.issubset(ALLOWED_MODIFIERS):
            return None
    if body.endswith("^"):
        body = body[:-1]
    if any(ch in body for ch in ("/", "*", "?", "=", ":")):
        return None
    return normalize_domain(body)


def extract(path: Path, mode: str) -> list[str]:
    if mode not in {"block", "allow"}:
        raise ValueError(f"unsupported adblock mode: {mode!r}")

    rules: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith(("!", "#", "[")):
            continue
        if "##" in line or "#@#" in line or "#?#" in line:
            continue

        # Exception rule: @@||domain^
        if line.startswith("@@||"):
            if mode == "allow":
                dom = _parse_abp_body(line[4:])
                if dom:
                    rules.append(dom)
            continue

        if mode == "allow":
            continue

        # Block rule: ||domain^
        if line.startswith("||"):
            dom = _parse_abp_body(line[2:])
            if dom:
                rules.append(dom)
            continue

        # Hosts format: 0.0.0.0 domain  or  127.0.0.1 domain
        parts = line.split()
        if len(parts) >= 2 and parts[0] in {"0.0.0.0", "127.0.0.1", "::", "::1"}:
            dom = normalize_domain(parts[1])
            if dom and dom != "localhost":
                rules.append(dom)
            continue

        # Plain domain line
        if len(parts) == 1 and not any(ch in parts[0] for ch in ("/", "*", "^", "$", "|")):
            dom = normalize_domain(parts[0])
            if dom:
                rules.append(dom)

    return rules
