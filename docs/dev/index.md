# Contributor Documentation

Internal documentation for maintaining the pipeline. User-facing material lives
under the other `docs/` sections; see the [documentation index](../index.md).

## Pages

| Page | Purpose |
|------|---------|
| [Setup](setup.md) | Toolchain, sibling checkout, first build, and local checks |
| [Build and Run](build-and-run.md) | Pipeline commands, cached inputs, staging installs, and verification |
| [Project Layout](project-layout.md) | Directory ownership and the data-only boundary |
| [Change Workflow](workflow.md) | Code-to-documentation triggers, review gates, and release hygiene |

## Ground Rules

1. This repository owns data and distribution. It does not own a DRB encoder.
2. `daer-drb` from the sibling `daer` checkout is the only compiler.
3. Upstream `.dat` files and `dist/` are generated; neither is committed.
4. A missing tag, an empty artifact, or an unreadable overlay is a failure, not
   a warning.
5. `config/` and `rules/` are the source of truth; the artifact tables are the
   user-facing contract.
