# Tracked rule sources

This directory is the **authoring layer**. GitHub tracks these files; the rebuilt
`.drb` artifacts do not go into Git.

It is intentionally empty apart from this README until you opt a tag into `overlay` or
`authored` mode. Tags using the default `upstream` mode are generated from the upstream
`.dat` at build time and written to `.cache/rules/` and `dist/rules/`; they are not
written back into this directory.

Rules are Canonical Rule Source (CRS v3, ADR-0045). A file starts with an optional
frontmatter block carrying the set name, followed by one rule per line:

```text
---
name: geoip-private
---

10.0.0.0/8
172.16.0.0/12
192.168.0.0/16
2001:db8::/32
203.0.113.1..203.0.113.50
=localhost
```

| Form | Meaning |
| :--- | :--- |
| `192.0.2.0/24` | IP prefix |
| `192.0.2.1` | single host |
| `192.0.2.1..192.0.2.50` | inclusive IP range |
| `example.com` | suffix match |
| `.example.com` | subdomains only |
| `=example.com` | exact match |
| `# comment` | ignored |

The legacy `ip:` prefix and `-` ranges are retired by ADR-0045; the v3 parser rejects
them with a migration hint. `keyword:` and `regex:` are not part of CRS and are
rejected. The frontmatter key is limited to `name`.

## Modes

`config/rules.toml` selects one mode per tag.

### `upstream` (default)

The full rule set is generated from the upstream `.dat`. Nothing in `rules/` is
read. This keeps the repository small for categories that are entirely upstream
data.

### `overlay`

The upstream rule set is generated, then the tracked overlay is appended.

```toml
[rules.geosite.cn]
mode = "overlay"
overlay = "rules/geosite-cn.extra.rules"
```

Create `rules/geosite-cn.extra.rules` with only your additions. An overlay may omit
the frontmatter because it is merged into the generated set:

```text
# Maintainer additions for geosite-cn.
=login.example.com
example.org
203.0.113.0/24
```

The generated upstream rules remain in `.cache/` and are never committed.

### `authored`

The tracked file is the complete rule set; no upstream category is read.

```toml
[rules.geoip.private]
mode = "authored"
file = "rules/geoip-private.rules"
```

```text
---
name: geoip-private
---

10.0.0.0/8
172.16.0.0/12
192.168.0.0/16
=localhost
```

## How merging works

`tools/merge_rules.py` is the merge step; there is no second merge script to add.
For an `overlay` tag, `scripts/build.sh` runs the equivalent of:

```bash
python3 tools/merge_rules.py \
    --base .cache/rules/geosite-cn.rules \
    --overlay rules/geosite-cn.extra.rules \
    --output .cache/rules/geosite-cn.final.rules
```

The result is one CRS v3 file containing one frontmatter block, the upstream base,
and your overlay. It preserves comments and removes duplicate rule lines. The
compiler then performs the real normalization: IP interval merging, domain sorting, and
deduplication.

The merged file is compiled into `dist/geosite-cn.drb` and copied to
`dist/rules/geosite-cn.rules` for audit. `authored` mode skips the merge and compiles the
tracked file directly. `upstream` mode uses the generated base with no overlay.

This merge is **base + overlay for one artifact**. It does not combine `geosite-cn` and
`geoip-cn` into a single `.drb`; those remain separate providers so the kernel can keep
the IP path and the domain path distinct (ADR-0036). A mixed IP-and-domain artifact is
possible only as a deliberately `authored` file for an isolated enterprise set.

## Building one file or all files

`tools/make_rules.py` is the ad-hoc source-to-rules tool:

```bash
# One site category -> one reviewable file.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --select geosite:cn -o /tmp/geosite-cn.rules

# Site + IP + user additions -> one mixed rules file.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --geoip .cache/geoip.dat \
    --select geosite:cn --select geoip:cn \
    --extra rules/company.extra.rules --name company-cn \
    -o /tmp/company-cn.rules

# Every configured artifact -> one rules file per artifact.
python3 tools/make_rules.py --all --output-dir /tmp/rules
```

`--all` honors `config/rules.toml` (`upstream`, `overlay`, `authored`). The tool writes
`.rules` text only; compile with `daer-drb compile`, or use `scripts/build.sh` when you
want the release artifacts.

## Build output

`scripts/build.sh` writes:

- `dist/*.drb` — compiled artifacts;
- `dist/rules/*.rules` — the exact CRS v3 text each artifact was compiled from;
- `dist/rules.tar.gz` — the same audit trail as one release asset;
- `dist/sha256sums.txt` and `dist/manifest.json`.

`dist/` and `.cache/` are gitignored. Only this `rules/` directory is tracked.
