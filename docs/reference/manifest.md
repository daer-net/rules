# Manifest and Checksums

Every build writes two integrity files:

```text
dist/sha256sums.txt    conventional file hashes
dist/manifest.json     artifact metadata and payload checksums
```

They answer different questions and neither replaces the other.

## `sha256sums.txt`

One line per release file, in the format `sha256sum -c` reads:

```text
<sha256>  geosite-cn.drb
<sha256>  geoip-cn.drb
...
<sha256>  rules.tar.gz
```

Verify from `dist/`:

```bash
cd dist
sha256sum -c sha256sums.txt
```

This proves the files are the bytes the build wrote. It does not say whether the
rule content changed since the previous release.

## `manifest.json`

Top-level fields:

| Field | Type | Meaning |
|-------|------|---------|
| `generated_at` | string | UTC build time, `YYYY-MM-DDTHH:MM:SSZ` |
| `generated_by` | string or null | `daer-drb --version` output |
| `artifact_count` | integer | Number of `.drb` files |
| `sources` | array | Upstream `.dat` inputs used by this build |
| `artifacts` | array | One entry per `.drb` |
| `pipeline` | object | CI provenance, present only in GitHub Actions |

### `sources[]`

| Field | Meaning |
|-------|---------|
| `name` | Logical label (`geosite.dat` or `geoip.dat`) |
| `file` | Basename of the input |
| `sha256` | Hash of the upstream file |
| `size` | Size in bytes |

A changed source hash traces a release back to changed input data.

### `artifacts[]`

| Field | Meaning |
|-------|---------|
| `file` | Artifact filename |
| `name` | Rule-set name reported by `inspect` |
| `sha256` | Hash of the file bytes |
| `content_sha256` | DRB payload checksum from `inspect` |
| `size` | File size in bytes |
| `v4_intervals` | Number of IPv4 intervals |
| `v6_intervals` | Number of IPv6 intervals |
| `domain_patterns` | Number of domain patterns |

`sha256` and `content_sha256` usually move together, but they answer different
questions:

| Field | Changes when | Use it for |
|-------|--------------|------------|
| `sha256` | Any file byte changes | Verifying a download |
| `content_sha256` | The rule payload changes | Deciding whether an update is real |

DRB v2 is deterministic, so a rebuild from unchanged inputs produces the same
bytes and the same `content_sha256`. `should_publish.py` compares only
`content_sha256`; that is why an unchanged daily rebuild does not create a new
release.

### `pipeline`

Present when the build runs in GitHub Actions:

| Field | Source |
|-------|--------|
| `repository` | `GITHUB_REPOSITORY` |
| `commit` | `GITHUB_SHA` |
| `run_id` | `GITHUB_RUN_ID` |
| `compiler_ref` | `DAER_REF` |

These fields are omitted when the environment variable is absent, so a local
manifest stays honest about having no CI provenance.

## Release Assets

A release contains:

```text
*.drb
rules.tar.gz
sha256sums.txt
manifest.json
```

`rules.tar.gz` is a deterministic archive of `dist/rules/`, the exact CRS text
each artifact was compiled from. It is an audit asset, not a provider input.

## Inspect Without Parsing

This repository does not decode DRB framing. `manifest.py` shells out to
`daer-drb inspect` and reads the fields it prints. If the reader stops exposing
a required field, the manifest step fails instead of inventing a substitute.

```bash
daer-drb inspect dist/geosite-cn.drb
```

The `sha256` line printed by `inspect` is the payload checksum recorded as
`content_sha256`.
