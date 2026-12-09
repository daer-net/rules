# ADR-0001: Three-Tier Taxonomy and Three-Stage Pipeline

- **Status:** Accepted
- **Date:** 2026-12-09
- **Scope:** Local to `daer-net/rules` (binds repository layout, config schema, and build/release pipeline; upstream DRB format and CRS v3 grammar remain governed by `daer` ADRs).

---

## Context

The initial `drb-sets` pipeline wrapped a single secondary bundle (`Loyalsoldier/v2ray-rules-dat`'s `geosite.dat` and `geoip.dat`) and mirrored its flat `geosite-*` / `geoip-*` naming. That design has four structural flaws:

1. **Conflated domains of concern.** Geography (China IPs/sites), ad/tracker blocking, and enterprise/service routing (AI, Google, Netflix, Cloudflare) were mixed under `geosite-*` / `geoip-*`.
2. **Secondary binary dependency.** Unpacking Protobuf `.dat` files added an opaque repackaging hop between authoritative upstream sources and CRS v3 text.
3. **No multi-source composition.** A rule set could only come from one `.dat` tag plus one optional overlay, making it impossible to combine multiple DNS adblock lists or pull official vendor IP ranges.
4. **No structural drift guards.** Upstream format changes or misclassifications could silently shrink a rule set or poison critical domains.

---

## Decision

### 1. Three-Tier Taxonomy

Every published `.drb` artifact belongs to exactly one category, reflected in its filename prefix and config file under `config/sets/`:

| Category | Config File | Naming Pattern | Responsibility |
| :--- | :--- | :--- | :--- |
| **Geo** | `config/sets/geo.toml` | `geo-<name>-ip.drb`, `geo-<name>-site.drb` | Geographic regions and private/reserved address space only. |
| **AdBlock** | `config/sets/adblock.toml` | `adblock.drb`, `adblock-allow.drb` | DNS/network-layer ad, tracker, and telemetry blocking plus explicit allowlist (`@@` exceptions). |
| **Service** | `config/sets/service.toml` | `svc-<name>-site.drb`, `svc-<name>-ip.drb` | Enterprise platforms and specific services (AI, Google, Netflix, Telegram, Cloudflare, Apple, etc.). |

#### Topology & Kind Purity
- **Coarse-grained by routing action** (`daer` ADR-0019): create a set only when operators need a distinct routing decision (`direct`, `block`, or a dedicated outbound/election).
- **Strict IP/domain separation** (`daer` ADR-0036): every set declares `kind = "domain"` or `kind = "ip"`. Mixing both in one `.drb` forces `daer` to defer the IP half off the eBPF fast path. Stage 2 rejects any cross-kind entry.

### 2. Direct Upstream Sources + Thin Local Authoring

`daer-net/rules` stops consuming `geosite.dat` / `geoip.dat` and pulls directly from primary or canonical plain-text upstream sources declared in `config/sources.toml`:

- **Geo IP:** RIR/BGP-derived plain CIDR feeds (e.g., `china-operator-ip`) + RFC private ranges in `rules/geo/`.
- **Geo Site:** `v2fly/domain-list-community` + `felixonmars/dnsmasq-china-list`.
- **AdBlock:** DNS-grade domain lists (e.g., HaGeZi, anti-AD) with `@@` exception rules extracted into `adblock-allow.drb`.
- **Service Site:** `v2fly/domain-list-community` (the canonical community upstream) + small local overlays/authored sets under `rules/service/` (e.g., `svc-ai-cn`).
- **Service IP:** Official vendor IP feeds (Telegram, Cloudflare, Google, Fastly, GitHub) and BGP ASN CIDRs (`ipverse/asn-ip`).

### 3. Three-Stage Pipeline

The pipeline is strictly partitioned into three composable stages:

```text
Stage 1: Fetch          config/sources.toml  ──▶  .cache/raw/* + sources.json
Stage 2: Normalize      .cache/raw/* + rules/ ──▶  dist/rules/<set>.rules (CRS v3)
Stage 3: Pack & Guard   dist/rules/*.rules   ──▶  daer-drb compile/inspect/test
                                              ──▶  dist/*.drb + rules.tar.gz
                                                   + sha256sums.txt + manifest.json
                                              ──▶  GitHub Release (05:30 CST daily)
```

- **Stage 1 (`tools/fetch.py`):** Performs all network I/O, writes atomically to `.cache/raw/`, and records SHA-256 and byte sizes in `.cache/raw/sources.json`. Supports `--offline` when `.cache/raw/` is already populated.
- **Stage 2 (`tools/normalize.py` + `tools/adapters/`):** Pure, offline transformation. Each upstream format has a thin adapter (`v2fly`, `adblock`, `cidr`, `dnsmasq`, `json_ip`, `local`) that emits CRS v3 rules, enforces `kind` purity, strips unsupported syntax (CSS, URL paths, regex, `@attributes`), performs line-level deduplication, and writes 1-to-1 `dist/rules/<set>.rules`.
- **Stage 3 (`scripts/build.sh` + `tools/guard.py` + `tools/manifest.py`):** Invokes the upstream `daer-drb` binary (only stage that depends on `daer-drb`). `daer-drb compile` performs canonical semantic deduplication (IP interval merging, reverse-label sorting, and parent-suffix subsumption).

### 4. Drift & Regression Guards

Because `config/sets/` is a stable contract for downstream `daer` deployments while upstream sources evolve daily, Stage 3 enforces three automated guards before any release is published:

1. **Fail-Fast Completeness:** Any missing upstream source, unknown selector, zero-rule output, or `daer-drb inspect` failure aborts the build. Partial releases are forbidden.
2. **Volume-Drop Guard (`tools/guard.py`):** Compares compiled counts against the previous release `manifest.json`. A single-run drop exceeding the configured threshold (default 50%) aborts the release to catch silent upstream format changes.
3. **Canary Assertions (`tools/guard.py`):** Each set in `config/sets/*.toml` may declare `must_match` and `must_not_match` probes executed via `daer-drb test`. Misclassification or upstream poisoning fails CI before publication.

---

## Consequences

- **Clean break:** `config/*-tags.txt`, `config/rules.toml`, `tools/dat_to_rules.py`, `tools/make_rules.py`, `tools/rule_plan.py`, and `tools/merge_rules.py` are retired and removed.
- **Artifact rename:** Published filenames move from `geosite-*.drb` / `geoip-*.drb` / `authored-*.drb` to `geo-*`, `adblock*`, and `svc-*`.
- **No-encoder boundary preserved:** `daer-net/rules` remains a pure Python/Shell data pipeline with zero DRB binary framing code; `daer-drb` remains the sole encoder and verifier.
