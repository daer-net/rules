# Project Layout

The repository is a data pipeline with a small tracked authoring layer. Every
top-level directory has one job.

## Source Tree

```text
install.sh                verify -> install -> print configuration hints
config/
  geosite-tags.txt        which domain artifacts exist
  geoip-tags.txt          which IP artifacts exist
  rules.toml              per-tag source mode: upstream | overlay | authored
rules/
  README.md               authoring contract
  <kind>-<tag>.extra.rules  tracked overlay additions
  <kind>-<tag>.rules        fully authored sets
scripts/
  build.sh                plan -> generate -> merge -> compile -> checksums
tools/
  dat_to_rules.py         unpack one legacy .dat category into CRS
  make_rules.py           ad-hoc source -> one file or all configured files
  rule_plan.py            resolve source mode per tag
  merge_rules.py          merge one base with one overlay
  manifest.py             hashes and artifact metadata
  should_publish.py       content-change gate for releases
docs/                     documentation (this tree)
.github/workflows/
  ci.yml                  structural and pipeline checks on pushes/PRs
  build-drb.yml           scheduled build and release publishing
.cache/                   generated upstream .dat and base rules; gitignored
dist/                     generated artifacts and metadata; gitignored
LICENSE                   AGPL-3.0-only
README.md                 project pitch, artifact tables, quick start
```

## Ownership

| Area | Owns | Must not do |
|------|------|-------------|
| `config/` | The published tag set and per-tag source policy | Hide a tag addition in `rules/` alone |
| `rules/` | Human-authored overlays and complete sets | Contain generated upstream output |
| `install.sh` | Selecting, validating, and copying artifacts into daer | Parse or emit DRB framing, or edit daer configuration |
| `scripts/` | Shell entry points for building | Parse or emit DRB framing |
| `tools/` | Python planning, conversion, merging, and metadata logic | Parse or emit DRB framing |
| `dist/` | Build output | Be committed or edited by hand |
| `docs/` | Explanation, tasks, and contracts | Duplicate the upstream format specification |

## The Data-Only Boundary

This repository has no `Cargo.toml` and no `src/`. A Cargo manifest here would
mean a second DRB implementation, and its artifacts could drift from what
`daer` reads. CI checks for this before building.

The pipeline may call `daer-drb`, read its `inspect` output, and compare its
bytes. It may not know the magic bytes, header layout, or payload checksum
offset. Those belong to the producer.

## Generated Paths

| Path | Produced by | Committed |
|------|-------------|-----------|
| `.cache/geosite.dat`, `.cache/geoip.dat` | Download or explicit input | No |
| `.cache/rules/*.rules` | `tools/dat_to_rules.py` / `tools/merge_rules.py` | No |
| `dist/*.drb` | `daer-drb compile` | No |
| `dist/rules/*.rules` | Build audit copies | No |
| `dist/rules.tar.gz` | `scripts/build.sh` archive step | No |
| `dist/sha256sums.txt`, `dist/manifest.json` | Build metadata | No |

Only `config/`, `rules/`, `scripts/`, `tools/`, `docs/`, the workflows, and the
top-level project files are tracked.
