# Architecture Decision Records

Decisions that shape the DRB format, provider topology, and rule syntax live in
the upstream `daer` workspace. This repository does not maintain a second,
divergent decision log: a local format decision would be a second source of
truth, which is the drift the no-encoder boundary exists to prevent.

## Relevant Upstream Decisions

| ADR | Subject | Why it binds this repository |
|-----|---------|------------------------------|
| [0014](https://github.com/daer-net/daer/blob/main/docs/adr/0014-drb-rule-binary-and-providers.md) | DRB compiled artifacts and declarative providers | Defines `.drb` as the distribution format and `[[rule-set]]` as the consumer contract |
| [0015](https://github.com/daer-net/daer/blob/main/docs/adr/0015-cli-is-four-verbs.md) | Producers are not shipped inside the runtime | Keeps `daer-drb` a separate producer and this repository data-only |
| [0019](https://github.com/daer-net/daer/blob/main/docs/adr/0019-rule-asset-topology-and-lookup-mechanics.md) | Coarse-grained provider topology | Explains the small, action-oriented artifact set and the match-set ceiling |
| [0031](https://github.com/daer-net/daer/blob/main/docs/adr/0031-drb-v2-and-canonical-rules.md) | DRB v2 binary ABI and Canonical Rule Source | Defines the format `daer-drb` writes and the text the pipeline reviews |
| [0032](https://github.com/daer-net/daer/blob/main/docs/adr/0032-flat-front-coded-domain-table.md) | Flat, front-coded domain table | Explains the artifact size and lookup behavior |
| [0033](https://github.com/daer-net/daer/blob/main/docs/adr/0033-one-domain-table-two-vocabularies.md) | One domain table, no pattern engines | Explains why `keyword:` and `regex:` cannot be published |
| [0036](https://github.com/daer-net/daer/blob/main/docs/adr/0036-canonical-rule-source-v2-and-symbolic-syntax.md) | Symbolic domain syntax and topology discipline | Defines suffix, subdomain-only, exact, and the IP/domain split |
| [0037](https://github.com/daer-net/daer/blob/main/docs/adr/0037-per-provider-refresh-cadence.md) | Per-provider refresh cadence | Explains file versus HTTP provider update behavior |
| [0039](https://github.com/daer-net/daer/blob/main/docs/adr/0039-remove-rule-attributes.md) | Remove rule attributes | Explains why CRS carries patterns, not `@` provenance |
| [0045](https://github.com/daer-net/daer/blob/main/docs/adr/0045-canonical-rule-source-v3-orthogonal-grammar.md) | CRS v3 orthogonal grammar | Defines the accepted text grammar used by `rules/` |

## Local Project Decisions

| ADR | Subject | Scope |
|-----|---------|-------|
| [0001](0001-taxonomy-and-pipeline.md) | Three-tier taxonomy and three-stage pipeline | `geo`/`adblock`/`service` split, direct upstream sources, Fetch→Normalize→Pack pipeline, and drift guards |

Repository-level boundary invariants enforced by CI:

- **No DRB encoder here.** `ci.yml` rejects a crate or framing knowledge in the
  pipeline; see [Architecture](../explanation/architecture.md).
- **Generated data is not committed.** `dist/` and `.cache/` are ignored and
  releases are GitHub assets.
- **A missing or empty artifact is a build failure.** `build.sh` refuses to
  publish a partial release.
