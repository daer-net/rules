# Rule-Set Topology

The artifact list is a routing design, not a mirror of the upstream archive.
The right question is "which outbound action needs a distinct decision?", not
"which categories exist in the source data?"

## Coarse-Grained Providers

`daer` evaluates routing rules in order. A provider is a match set; declaring a
separate provider for every website produces many small sets and destroys cache
locality. It can also exceed the datapath's fixed match-set ceiling and force
flows back to the userspace relay.

The recommended shape is a small number of providers grouped by action:

| Provider | Action | Update cadence |
|----------|--------|----------------|
| `geosite-category-ads-all` | `block` | high |
| `geoip-private` | `direct` | low |
| `geoip-cn` | `direct` | low |
| `geosite-cn` | `direct` | medium |
| `geosite-geolocation-!cn` | `proxy` | medium |

The exact names can vary; the point is that each provider corresponds to a
routing decision, not to a single website.

## Keep IP and Domain Separate

The standard set keeps `geoip-cn.drb` and `geosite-cn.drb` separate. They are
different artifacts, not duplicates:

- `geoip-cn.drb` contains IP intervals and can be evaluated on the first packet;
- `geosite-cn.drb` contains domains and requires a sniffed name before it can
  match.

Put the IP provider before the domain provider in `[routing]`:

```toml
[routing]
rules = [
    "rule-set(geoip-cn) -> direct",
    "rule-set(geosite-cn) -> direct",
]
fallback = "proxy"
```

A mixed artifact is possible only as a deliberately authored file. It is
reasonable for an isolated enterprise set that needs one atomic update and
accepts userspace deferral for its domain half. It is not the default for the
public set.

## Why the Set Is Coarse

The upstream geodata contains far more categories than an operator can use.
Publishing every category would:

- increase build and release size;
- increase per-generation load work;
- invite per-site providers;
- make the naming contract unstable when upstream adds or removes a category.

A tag belongs in `config/*-tags.txt` when an operator needs a distinct routing
decision. If a rule set needs to be edited, merge it from several sources in
`rules/` and publish one artifact, rather than post-processing binaries or
creating a provider per fragment.

## The Kernel Boundary

The eBPF datapath has a fixed array ceiling for match sets. When the lowered
policy exceeds it, `daer` reports a deferral reason and the flow falls back to
userspace. That is a correctness-preserving fallback, but it gives up
line-rate offload. The provider topology is therefore a performance contract,
not just a configuration style.

This is also why a release does not publish a monolithic archive containing
every tag. One provider per artifact, and a small number of artifacts, keeps the
policy representable in the kernel.

## Related Decisions

- [ADR-0019](https://github.com/daeuniverse/daer/blob/main/docs/adr/0019-rule-asset-topology-and-lookup-mechanics.md)
  — rule asset topology and lookup mechanics.
- [ADR-0031](https://github.com/daeuniverse/daer/blob/main/docs/adr/0031-drb-v2-and-canonical-rules.md)
  — DRB v2 and Canonical Rule Source.
- [ADR-0036](https://github.com/daeuniverse/daer/blob/main/docs/adr/0036-canonical-rule-source-v2-and-symbolic-syntax.md)
  — symbolic domain syntax and topology discipline.
- [ADR-0045](https://github.com/daeuniverse/daer/blob/main/docs/adr/0045-canonical-rule-source-v3-orthogonal-grammar.md)
  — CRS v3 grammar.

For operator-level configuration, see
[Install Artifacts into daer](../how-to/install-into-daer.md).
