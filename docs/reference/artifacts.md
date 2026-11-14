# Artifacts

Every release contains one DRB v2 file per published tag. The filename is the
provider identity users see:

```text
<kind>-<tag>.drb
```

`kind` is `geosite` (domain rules) or `geoip` (IP intervals). A tag may appear
in both kinds; they are different artifacts, not duplicates.

## Release URL

`releases/latest/download/<file>` always resolves to the newest release:

```text
https://github.com/daeuniverse/drb-sets/releases/latest/download/<file>
```

For a reproducible pin, use the release tag printed by GitHub:

```text
https://github.com/daeuniverse/drb-sets/releases/download/release-<date>-<run>/<file>
```

## Domain Sets (`geosite-*.drb`)

| Artifact | Default source |
|----------|----------------|
| `geosite-anthropic.drb` | upstream |
| `geosite-apple.drb` | upstream |
| `geosite-category-ads-all.drb` | upstream |
| `geosite-cn.drb` | upstream |
| `geosite-geolocation-!cn.drb` | upstream |
| `geosite-github.drb` | upstream |
| `geosite-google.drb` | upstream |
| `geosite-microsoft.drb` | upstream |
| `geosite-netflix.drb` | upstream |
| `geosite-openai.drb` | upstream |
| `geosite-private.drb` | upstream |
| `geosite-spotify.drb` | upstream |
| `geosite-steam.drb` | upstream |
| `geosite-telegram.drb` | upstream |
| `geosite-twitter.drb` | upstream |

## IP Sets (`geoip-*.drb`)

| Artifact | Default source |
|----------|----------------|
| `geoip-cloudflare.drb` | upstream |
| `geoip-cn.drb` | upstream |
| `geoip-facebook.drb` | upstream |
| `geoip-fastly.drb` | upstream |
| `geoip-google.drb` | upstream |
| `geoip-netflix.drb` | upstream |
| `geoip-private.drb` | upstream |
| `geoip-telegram.drb` | upstream |
| `geoip-twitter.drb` | upstream |

`apple`, `amazon`, and `microsoft` have no `geoip-*` artifact. The upstream
geodata does not carry them as IP categories; publishing an empty or
country-derived stand-in would route traffic the data never named.

A tag can appear in both tables. `geosite-google.drb` contains only Google
domains, while `geoip-google.drb` contains only Google IP prefixes. Keep them as
separate providers for the standard set.

## What an Artifact Contains

A DRB v2 file contains:

- disjoint, sorted IPv4 and IPv6 intervals;
- a domain pattern table with suffix, subdomain-only, and exact matches;
- a payload checksum that `daer-drb inspect` reports.

The compiler performs interval merging, domain sorting, and deduplication. The
text form is Canonical Rule Source (CRS v3):

```text
---
name: geosite-google
---

192.0.2.0/24
2001:db8::/32
203.0.113.1..203.0.113.50
domain.example
.subdomain.example
=exact.example
```

A bare domain is a suffix, `.domain` matches subdomains only, and `=domain` is
an exact match. IP entries are bare hosts, CIDRs, or `start..end` ranges.

## Selecting Artifacts

For normal operator deployments, prefer coarse-grained sets that correspond to
one routing action. The recommended core is:

```text
geosite-category-ads-all.drb   block
geoip-private.drb              direct
geoip-cn.drb                   direct
geosite-cn.drb                 direct
geosite-geolocation-!cn.drb    proxy
```

A tag is a distinct routing decision, not a mirror of every category in the
upstream archive. Adding hundreds of tiny providers increases per-generation
work and can exceed the datapath's match-set ceiling; see
[Rule-Set Topology](../explanation/rule-set-topology.md).

## Inspecting One Artifact

```bash
daer-drb inspect dist/geosite-google.drb
daer-drb test dist/geosite-google.drb www.google.com
daer-drb decompile dist/geosite-google.drb -o /tmp/google.rules
daer-drb compile /tmp/google.rules -o /tmp/google.drb
cmp dist/geosite-google.drb /tmp/google.drb
```

`inspect` is also how the manifest learns `content_sha256`; this repository does
not parse the binary itself.
