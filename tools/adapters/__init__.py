# SPDX-License-Identifier: AGPL-3.0-only
"""Format adapters for Stage 2 (Normalize).

Every adapter converts one upstream format into clean Canonical Rule Source
(CRS v3) rule strings. No adapter knows anything about DRB binary framing.
"""

from __future__ import annotations

import ipaddress
import re

# Valid DNS hostname labels (ASCII + punycode; allows single-label local names like `localhost`).
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_-]{0,61}[a-z0-9])?$")


def normalize_domain(raw: str) -> str | None:
    """Validates and normalizes a bare domain name, returning None if invalid."""
    domain = raw.strip().lower().rstrip(".")
    if not domain or len(domain) > 253 or ".." in domain:
        return None
    # Reject bare IP addresses masquerading as domains.
    try:
        ipaddress.ip_address(domain)
        return None
    except ValueError:
        pass
    labels = domain.split(".")
    for label in labels:
        if not _LABEL_RE.match(label):
            return None
    return domain


def normalize_ip(raw: str) -> str | None:
    """Validates and normalizes an IP address, CIDR, or start..end range."""
    token = raw.strip()
    if not token:
        return None
    if ".." in token:
        start_s, sep, end_s = token.partition("..")
        if not sep:
            return None
        try:
            start = ipaddress.ip_address(start_s.strip())
            end = ipaddress.ip_address(end_s.strip())
        except ValueError:
            return None
        if start.version != end.version or int(start) > int(end):
            return None
        return f"{start}..{end}"
    try:
        if "/" in token:
            net = ipaddress.ip_network(token, strict=False)
            return str(net)
        addr = ipaddress.ip_address(token)
        return str(addr)
    except ValueError:
        return None
