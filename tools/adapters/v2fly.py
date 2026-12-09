# SPDX-License-Identifier: AGPL-3.0-only
"""Adapter for v2fly/domain-list-community tarballs.

Reads `data/<select>` inside the archive, recursively expands `include:<name>`,
strips `@attribute` provenance tags (ADR-0039), maps `full:` to `=domain`,
and skips unsupported `regexp:` / `keyword:` entries (ADR-0033).
"""

from __future__ import annotations

import tarfile
from pathlib import Path

from adapters import normalize_domain


class V2FlyArchive:
    """In-memory index of `data/*` files inside a domain-list-community tarball."""

    def __init__(self, tarball: Path) -> None:
        self._files: dict[str, list[str]] = {}
        with tarfile.open(tarball, "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                parts = Path(member.name).parts
                # Archive layout: domain-list-community-master/data/<name>
                if len(parts) == 3 and parts[1] == "data":
                    extracted = tf.extractfile(member)
                    if extracted is not None:
                        self._files[parts[2]] = (
                            extracted.read().decode("utf-8", errors="replace").splitlines()
                        )
        if not self._files:
            raise SystemExit(f"error: no data/* entries found in v2fly archive: {tarball}")

    def extract(self, select: str) -> list[str]:
        rules: list[str] = []
        visiting: set[str] = set()
        visited: set[str] = set()

        def walk(name: str) -> None:
            if name in visited:
                return
            if name in visiting:
                return
            if name not in self._files:
                raise SystemExit(f"error: v2fly category {name!r} not found in archive")
            visiting.add(name)
            for raw in self._files[name]:
                line = raw.split("#", 1)[0].strip()
                if not line:
                    continue
                # Strip @attribute tokens (e.g. `example.com @cn`).
                tokens = line.split()
                entry = tokens[0]
                if entry.startswith("include:"):
                    walk(entry.split(":", 1)[1].strip())
                    continue
                if entry.startswith("regexp:") or entry.startswith("keyword:"):
                    continue
                if entry.startswith("full:"):
                    dom = normalize_domain(entry.split(":", 1)[1])
                    if dom:
                        rules.append(f"={dom}")
                elif entry.startswith("domain:"):
                    dom = normalize_domain(entry.split(":", 1)[1])
                    if dom:
                        rules.append(dom)
                else:
                    dom = normalize_domain(entry)
                    if dom:
                        rules.append(dom)
            visiting.remove(name)
            visited.add(name)

        walk(select)
        return rules
