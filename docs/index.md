# drb-sets Documentation

`drb-sets` publishes pre-compiled **DRB** (`daer` Rule Binary) artifacts for
[`daer`](https://github.com/daeuniverse/daer). The repository is a data
pipeline: tracked rule sources and tag policy are compiled by `daer-drb` from
the `daer` workspace, then published as GitHub Release assets.

Start with the [README](../README.md) for the project pitch and the shortest
build path.

## Sections

| Section | Purpose |
|---------|---------|
| [Tutorials](tutorials/01-getting-started.md) | Build, install, and route with the artifacts for the first time |
| [How-to guides](how-to/index.md) | Task-oriented recipes for building, installing, authoring, and releasing |
| [Reference](reference/index.md) | Artifact names, tag policy, script options, and manifest fields |
| [Explanation](explanation/index.md) | Pipeline architecture, the no-encoder rule, and provider topology |
| [ADRs](adr/index.md) | Index of upstream `daer` decisions that bind this repository |
| [Contributor docs](dev/index.md) | Setup, local verification, layout, and change workflow |

## Orientation

- First successful build and install: read
  [Getting Started](tutorials/01-getting-started.md).
- Installing an existing `dist/` into a `daer` host: read
  [Install Artifacts into daer](how-to/install-into-daer.md).
- Adding a domain or IP override: read
  [Author Overlays and Authored Sets](how-to/author-rule-overlays.md).
- Looking for an artifact name: read
  [Artifacts Reference](reference/artifacts.md).
- Looking for a script flag or environment variable: read
  [Scripts Reference](reference/scripts.md).
- Understanding why this repository has no Rust crate: read
  [Architecture](explanation/architecture.md).
- Choosing how many providers to declare: read
  [Rule-Set Topology](explanation/rule-set-topology.md).
- Setting up a development checkout: read
  [Setup](dev/setup.md).

## Relationship to daer

The compiler is `crates/daer-drb` in the `daer` workspace. This repository does
not encode DRB and does not duplicate the header, payload, or checksum layout.
That boundary is enforced in CI, not just documented; see
[Architecture](explanation/architecture.md).

For daer's operator view of these files, see the upstream guide
[Install DRB Rule Sets Manually](https://github.com/daeuniverse/daer/blob/main/docs/how-to/drb-sets-manual-install.md).
