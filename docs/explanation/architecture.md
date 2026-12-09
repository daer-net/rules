# Architecture

`daer-net/rules` is a pure data pipeline, governed by [ADR-0001](../adr/0001-taxonomy-and-pipeline.md).
It organizes rule sets into three tiers (**Geo**, **AdBlock**, **Service**) and builds them
through three decoupled stages:

```text
Stage 1: Fetch          config/sources.toml  ──▶  .cache/raw/* + sources.json
Stage 2: Normalize      .cache/raw/* + rules/ ──▶  dist/rules/<set>.rules (CRS v3)
Stage 3: Pack & Guard   dist/rules/*.rules   ──▶  daer-drb compile/inspect/test
                                              ──▶  dist/*.drb + rules.tar.gz
                                                   + sha256sums.txt + manifest.json
                                              ──▶  GitHub Release
```

## Boundaries

1. **No DRB encoder here.** Only Stage 3 calls `daer-drb` from `../daer/crates/daer-drb`.
   Stage 1 and Stage 2 depend only on Python 3.11+ stdlib.
2. **Strict IP/domain separation (`daer` ADR-0036).** Every set in `config/sets/*.toml`
   declares `kind = "domain"` or `kind = "ip"`. Stage 2 rejects cross-kind inputs so IP
   sets stay on `daer`'s eBPF fast path.
3. **Semantic deduplication in `daer-drb`.** Stage 2 performs format conversion and line-level
   deduplication; `daer-drb compile` performs canonical IP interval merging and reverse-label
   domain suffix subsumption.
4. **Automated drift guards (`tools/guard.py`).** Every build fails fast on missing/empty
   sets, runs `must_match` / `must_not_match` canary probes via `daer-drb test`, and blocks
   releases if an artifact's rule count drops beyond its `max_drop_ratio` threshold.
