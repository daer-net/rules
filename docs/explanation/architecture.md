# Architecture

`drb-sets` is a data pipeline, not a runtime component and not a DRB library.
It separates three things that change for different reasons:

```text
tracked author intent             generated upstream data            published bytes
─────────────────────             ───────────────────────            ───────────────
config/*-tags.txt   ─┐
config/rules.toml   ─┼─▶ plan ─┐
rules/*.rules       ─┘         │
                               ├─▶ merge ─▶ daer-drb compile ─▶ dist/*.drb
upstream .dat (CI)  ─▶ unpack ─┘                              ├─▶ dist/rules/*.rules
                                                              ├─▶ dist/manifest.json
                                                              └─▶ GitHub Release
```

Upstream `.dat` files and generated base rules exist only on the build runner.
Compiled `.drb` files exist only in release assets. `git clone` and `git log`
stay small, and a release is not a second source tree.

## The No-Encoder Boundary

The compiler is `crates/daer-drb` in the `daer` workspace. This repository
contains no Rust crate and no DRB framing code. That is deliberate:

- there is exactly one encoder, so a published artifact cannot drift from what
  `daer` reads;
- the repository does not need to track the magic bytes, header layout, payload
  checksum offset, or normalization rules;
- a format change is a `daer` change, not two coordinated changes.

The boundary is enforced, not just stated. CI fails when:

- `Cargo.toml` or `src/` exists at the repository root;
- the pipeline scripts contain DRB framing knowledge such as `DAER_MAGIC`,
  `DRB_HEADER`, or a hand-written payload checksum;
- an artifact does not decode with the `daer-drb` built from the current
  `daer` checkout.

The manifest follows the same rule. It asks `daer-drb inspect` for
`content_sha256`; it does not read the binary itself.

## The Three Inputs

| Layer | Location | Owner | Tracked |
|-------|----------|-------|---------|
| Author intent | `config/*-tags.txt`, `config/rules.toml`, `rules/` | This repository | Yes |
| Upstream data | `.cache/geosite.dat`, `.cache/geoip.dat` | Upstream geodata project | No |
| Compiled output | `dist/` | The build | No |

`tools/rule_plan.py` is the only resolver of author intent. `build.sh`
consumes its tab-separated plan, so the source-mode policy is not duplicated in
shell.

`tools/dat_to_rules.py` converts one upstream category into Canonical Rule
Source. `tools/merge_rules.py` appends one tracked overlay. `daer-drb` does
the real normalization: IP interval merging, domain sorting, and
deduplication.

## Determinism

DRB v2 is deterministic. Rebuilding unchanged rule text produces byte-identical
artifacts. This gives the release process two useful properties:

- `sha256` is stable for the same inputs, so a re-download can be verified;
- `content_sha256` changes only when the rule payload changes, so an unchanged
  daily rebuild creates no release.

The release workflow compares `content_sha256` against the latest published
manifest. A network failure counts as a change rather than silently suppressing
a release.

## Why the Pipeline Refuses Partial Success

A tag that disappears upstream is not skipped. The build fails. An artifact that
decodes to zero rules is not published. A tracked overlay that cannot be read is
not silently replaced by the upstream base. These are all cases where a
"successful" release would quietly remove policy from a host, so the pipeline
treats them as failures.

`ALLOW_MISSING` exists for the narrow case where a retirement is known and
intentional; it is an explicit, reviewable exception, not a default.

## Related Decisions

The upstream decisions that bind this repository:

- [ADR-0014](https://github.com/daeuniverse/daer/blob/main/docs/adr/0014-drb-rule-binary-and-providers.md)
  — DRB compiled artifacts and declarative providers.
- [ADR-0019](https://github.com/daeuniverse/daer/blob/main/docs/adr/0019-rule-asset-topology-and-lookup-mechanics.md)
  — coarse-grained provider topology.
- [ADR-0031](https://github.com/daeuniverse/daer/blob/main/docs/adr/0031-drb-v2-and-canonical-rules.md)
  — DRB v2 binary ABI and Canonical Rule Source.
- [ADR-0037](https://github.com/daeuniverse/daer/blob/main/docs/adr/0037-per-provider-refresh-cadence.md)
  — per-provider refresh cadence.
- [ADR-0039](https://github.com/daeuniverse/daer/blob/main/docs/adr/0039-remove-rule-attributes.md)
  — CRS carries patterns, not provenance attributes.
- [ADR-0045](https://github.com/daeuniverse/daer/blob/main/docs/adr/0045-canonical-rule-source-v3-orthogonal-grammar.md)
  — CRS v3 grammar.

See the [ADR index](../adr/index.md) for a compact table.
