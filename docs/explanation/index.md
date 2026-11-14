# Explanation

Conceptual background for the pipeline and the decisions behind its shape.
These pages explain why the repository is organized this way; they link to the
upstream `daer` ADRs where the binding decision lives.

## Pages

| Page | Purpose |
|------|---------|
| [Architecture](architecture.md) | The three-layer input model, the no-encoder boundary, and CI enforcement |
| [Rule-Set Topology](rule-set-topology.md) | Why providers are coarse-grained, why IP and domain sets stay separate, and what breaks at the kernel boundary |
| [Artifacts Reference](../reference/artifacts.md) | Exact names and URL shapes for the published files |
