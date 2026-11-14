# Pipeline Configuration

The pipeline reads three tracked inputs:

```text
config/geosite-tags.txt    which domain artifacts exist
config/geoip-tags.txt      which IP artifacts exist
config/rules.toml          where each tag's rules come from
```

`rules/` holds the tracked overlay and authored files. Upstream `.dat` files and
compiled artifacts are generated, not tracked.

## Tag Lists

One tag per line. Blank lines and `#` comments are ignored. A tag cannot contain
whitespace and must not be duplicated.

```text
# config/geosite-tags.txt
cn
google
category-ads-all
private
geolocation-!cn
```

Every tag listed here must exist in the upstream file unless it is `authored` or
named in `ALLOW_MISSING`. A missing tag fails the build; it does not silently
disappear from the release.

## Source Policy

```toml
# config/rules.toml
[defaults]
mode = "upstream"

[rules.geosite.cn]
mode = "overlay"
overlay = "rules/geosite-cn.extra.rules"

[rules.geoip.private]
mode = "authored"
file = "rules/geoip-private.rules"
```

| Key | Type | Meaning |
|-----|------|---------|
| `defaults.mode` | `upstream`, `overlay`, or `authored` | Mode for a tag not listed under `rules` |
| `rules.<kind>.<tag>.mode` | string | Per-tag override |
| `rules.<kind>.<tag>.overlay` | path | Valid only with `mode = "overlay"` |
| `rules.<kind>.<tag>.file` | path | Valid only with `mode = "authored"` |

`kind` is `geosite` or `geoip`. Paths are relative to the repository root.

### Modes

| Mode | Reads | Output |
|------|-------|--------|
| `upstream` | The complete upstream category | Generated base |
| `overlay` | Upstream category plus the tracked overlay | Base merged with additions |
| `authored` | One tracked file only | The tracked file compiled directly |

An `upstream` entry may not have `overlay` or `file`. An `overlay` entry may not
have `file`; an `authored` entry may not have `overlay`.

### Default Paths

If the path key is omitted, the resolver uses:

```text
overlay:  rules/<kind>-<tag>.extra.rules
authored: rules/<kind>-<tag>.rules
```

## Validation

`tools/rule_plan.py` is the single resolver for source policy. It rejects:

- a missing or empty tag list;
- a duplicate tag;
- an unknown top-level key in `rules.toml`;
- an unknown `defaults` key;
- an unknown kind;
- an unknown mode;
- a `rules.<kind>.<tag>` entry for a tag not declared in the tag list;
- an overlay/authored file that does not exist;
- mixing `file` and `overlay` with the wrong mode.

`scripts/build.sh` consumes the plan and does not re-implement the policy.

## Canonical Rule Source

Tracked overlay and authored files use CRS v3. Metadata is optional and limited
to a `name` frontmatter key:

```text
---
name: geoip-private
---

10.0.0.0/8
172.16.0.0/12
192.168.0.0/16
2001:db8::/32
203.0.113.1..203.0.113.50
```

| Form | Match |
|------|-------|
| `192.0.2.0/24` | IP prefix |
| `192.0.2.1` | single host |
| `192.0.2.1..192.0.2.50` | inclusive range |
| `example.com` | suffix, including subdomains |
| `.example.com` | subdomains only |
| `=example.com` | exact host |
| `# comment` | ignored |

Retired and rejected syntax:

- `ip:` prefixes;
- `-` IP ranges;
- `keyword:` and `regex:`;
- `@attribute` provenance suffixes.

## Environment Variables

`scripts/build.sh` reads:

| Variable | Default | Purpose |
|----------|---------|---------|
| `DAER_DRB` | auto-discovered | Path to the upstream compiler |
| `DAER_DIR` | `../daer` | Root of the sibling daer checkout |
| `GEOSITE_DAT` | `.cache/geosite.dat` | Existing domain geodata |
| `GEOIP_DAT` | `.cache/geoip.dat` | Existing IP geodata |
| `ALLOW_MISSING` | empty | Comma-separated tags permitted to be absent upstream |

`install.sh` reads:

| Variable | Default | Purpose |
|----------|---------|---------|
| `DAER_RULES_DIR` | `/var/lib/daer/rules` | Install destination |
| `DAER_DRB` | auto-discovered | Decoder used to validate artifacts |
| `DAER_DIR` | `../daer` | Root of the sibling daer checkout |
| `DIST_DIR` | `<repo>/dist` | Artifact directory |
