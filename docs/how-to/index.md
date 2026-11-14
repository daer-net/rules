# How-to Guides

Task-oriented instructions for maintaining the pipeline and deploying its
artifacts. Each guide assumes a checkout with the sibling `daer` compiler
available.

## Guides

- [Build the Artifacts](build-artifacts.md) — compile `daer-drb`, run the
  pipeline, use cached inputs, and inspect the output.
- [Install Artifacts into daer](install-into-daer.md) — install to
  `/var/lib/daer/rules`, declare file providers, validate, update, and roll
  back.
- [Author Overlays and Authored Sets](author-rule-overlays.md) — add local
  domains or IP prefixes without giving up upstream data.
- [Verify a Build and Publish a Release](verify-and-release.md) — check
  checksums, round-trip artifacts, understand release gating, and exercise the
  CI workflow locally.

For first-time setup, see the
[Getting Started tutorial](../tutorials/01-getting-started.md). For exact
options, see the [Reference](../reference/index.md).
