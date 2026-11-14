# Scripts

All scripts are run from the repository root unless stated otherwise. Shell
entry points live in `scripts/`, and `install.sh` lives at the repository root.
Python implementations live in `tools/` and require Python 3.11 or later.

## `scripts/build.sh`

Runs the release pipeline. It has no positional options; behavior comes from
tracked inputs and environment variables.

```bash
DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

| Input | Effect |
|-------|--------|
| `config/*-tags.txt` | Artifact set |
| `config/rules.toml` | Source mode per tag |
| `rules/` | Overlay and authored files |
| `DAER_DRB` | Compiler path |
| `DAER_DIR` | Sibling daer checkout (default `../daer`) |
| `GEOSITE_DAT`, `GEOIP_DAT` | Reuse existing upstream files |
| `ALLOW_MISSING` | Comma-separated tags allowed to be absent upstream |

Outputs `dist/*.drb`, `dist/rules/*.rules`, `dist/rules.tar.gz`,
`dist/sha256sums.txt`, and `dist/manifest.json`. It removes previous generated
output under `dist/` and `.cache/rules/`; it never removes tracked `rules/`.

## `install.sh`

Installs and validates artifacts, then prints configuration hints.

```text
install.sh [OPTIONS] [ARTIFACT...]
```

An artifact may be named as a tag (`geosite-cn`), a filename
(`geosite-cn.drb`), or a path (`dist/geosite-cn.drb`).

| Option | Meaning |
|--------|---------|
| `-n`, `--dry-run` | Print commands and hints; write nothing |
| `-d`, `--dest DIR` | Destination directory (default `/var/lib/daer/rules`) |
| `-c`, `--compiler PATH` | `daer-drb` used for decode validation |
| `--core` | Install the recommended five-artifact set |
| `--no-sudo` | Fail instead of escalating privileges |
| `--no-verify` | Skip the decode check (not recommended) |
| `-h`, `--help` | Usage |

Environment: `DAER_RULES_DIR`, `DAER_DRB`, `DAER_DIR`, `DIST_DIR`.

The default is every `dist/*.drb`. `--core` selects:

```text
geosite-category-ads-all.drb
geoip-private.drb
geoip-cn.drb
geosite-cn.drb
geosite-geolocation-!cn.drb
```

The script verifies `sha256sums.txt` when present, decodes each selected
artifact with `daer-drb inspect`, installs with mode `0644` into a `0755`
directory, and prints one `[[rule-set]]` table per file plus a `[routing]` hint.
It does not edit `/etc/daer/config.toml`.

Printed provider names must be valid rule-expression identifiers
(`[A-Za-z0-9_./+-]`). The artifact tag `geolocation-!cn` contains `!`, so the
hint rewrites it to `geolocation-not-cn` while the filename stays canonical.

## `tools/rule_plan.py`

Resolves the source mode for every declared tag and prints tab-separated rows:

```text
kind<TAB>tag<TAB>mode<TAB>source
```

```bash
python3 tools/rule_plan.py
python3 tools/rule_plan.py --root /path/to/checkout
python3 tools/rule_plan.py --config /path/to/rules.toml
```

`source` is absolute for `overlay` and `authored` modes and empty for
`upstream`. This is the single place that decides source policy; `build.sh`
consumes the output.

## `tools/dat_to_rules.py`

Unpacks one legacy Protobuf category into CRS v3 text. It uses only the Python
standard library.

```bash
python3 tools/dat_to_rules.py --kind geosite --dat .cache/geosite.dat \
    --code cn -o /tmp/geosite-cn.rules
python3 tools/dat_to_rules.py --kind geoip --dat .cache/geoip.dat \
    --list
```

| Option | Meaning |
|--------|---------|
| `--kind {geosite,geoip}` | Input format |
| `--dat PATH` | Legacy `.dat` file |
| `--code CODE` | Category or country code |
| `--list` | List available codes and exit |
| `-o`, `--output PATH` | Output file; `-` means stdout (default) |

Upstream attribute fields are ignored. The output carries patterns only.

## `tools/make_rules.py`

Produces reviewable `.rules` text without compiling.

```bash
# One category.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --select geosite:cn \
    -o /tmp/geosite-cn.rules

# One mixed set.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --geoip .cache/geoip.dat \
    --select geosite:cn --select geoip:cn \
    --extra rules/company.extra.rules --name company-cn \
    -o /tmp/company-cn.rules

# Every configured artifact.
python3 tools/make_rules.py --all --output-dir /tmp/rules
```

| Option | Meaning |
|--------|---------|
| `--select KIND:TAG` | Read one category (repeatable) |
| `--all` | Emit every configured artifact |
| `--geosite PATH` | Domain database (default `.cache/geosite.dat`) |
| `--geoip PATH` | IP database (default `.cache/geoip.dat`) |
| `--extra PATH` | Additional rules file (repeatable, `--select` mode) |
| `--name NAME` | Name for a single merged output |
| `-o`, `--output PATH` | One output file |
| `--output-dir DIR` | One file per artifact |
| `--config PATH` | Source policy for `--all` |
| `--root PATH` | Repository root |

`--all` honors `upstream`, `overlay`, and `authored` exactly as `build.sh` does.
The tool does not compile; use `daer-drb compile` or `build.sh`.

## `tools/merge_rules.py`

Merges a generated base with one tracked overlay into a single CRS file. It is
also imported by `make_rules.py`, so overlay behavior has one implementation.

```bash
python3 tools/merge_rules.py \
    --base .cache/rules/geosite-cn.rules \
    --overlay rules/geosite-cn.extra.rules \
    --output .cache/rules/geosite-cn.final.rules
```

| Option | Meaning |
|--------|---------|
| `--base PATH` | Generated upstream rules |
| `--overlay PATH` | Tracked additions |
| `--output PATH` | Merged output |
| `--name NAME` | Override the set name |

The output has one frontmatter block, preserves comments, and removes duplicate
rule lines. The compiler still performs the real normalization.

## `tools/manifest.py`

Writes `dist/manifest.json` by asking `daer-drb inspect` about each artifact.

```bash
python3 tools/manifest.py \
    --dist dist \
    --compiler ../daer/target/release/daer-drb \
    --source geosite.dat=.cache/geosite.dat \
    --source geoip.dat=.cache/geoip.dat
```

| Option | Meaning |
|--------|---------|
| `--dist DIR` | Directory containing `.drb` files |
| `--compiler PATH` | Upstream `daer-drb` |
| `--source LABEL=PATH` | Upstream input to hash (repeatable) |

`build.sh` calls this automatically.

## `tools/should_publish.py`

Compares the current manifest's `content_sha256` values with a previous
manifest. Prints `true` when a release should be created and `false` otherwise.

```bash
python3 tools/should_publish.py \
    --manifest dist/manifest.json \
    --url https://github.com/daeuniverse/drb-sets/releases/latest/download/manifest.json

python3 tools/should_publish.py \
    --manifest dist/manifest.json \
    --previous /tmp/manifest.previous.json
```

| Option | Meaning |
|--------|---------|
| `--manifest PATH` | Current manifest |
| `--previous PATH` | Previous manifest on disk; overrides `--url` |
| `--url URL` | Previous published manifest |

A missing previous release or a network failure counts as a change, so an
outage cannot silently suppress a release.
