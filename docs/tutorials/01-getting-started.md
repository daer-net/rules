# Getting Started with drb-sets

This tutorial builds the upstream compiler, produces the DRB artifacts, installs
the recommended set into a `daer` host, and validates the routing change.
Run every command from the `drb-sets` repository root unless a step says
otherwise.

## Prerequisites

| Requirement | Why |
|-------------|-----|
| A sibling `daer` checkout at `../daer` | The only DRB compiler is `crates/daer-drb` in that workspace |
| Rust toolchain and Cargo | Build `daer-drb` |
| Python 3.11 or later | The pipeline uses `tomllib` |
| `curl` and `sha256sum` | Download upstream `.dat` files and verify artifacts |
| A `daer` installation on the target host | Load the `.drb` files and validate the configuration |
| Root access for `/var/lib/daer` | The default operator-managed rule directory |

The build does **not** require root. Only the install and daemon reload steps
do.

## Build the Compiler

Build `daer-drb` from the sibling checkout:

```bash
cargo build --release --manifest-path ../daer/Cargo.toml --bin daer-drb
../daer/target/release/daer-drb --version
```

The second command must print `daer-drb <version>`. A binary with another name
is rejected by the pipeline; it would be a second implementation of the format.

## Build the Artifacts

Run the pipeline:

```bash
DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

The script reads `config/geosite-tags.txt`, `config/geoip-tags.txt`, and
`config/rules.toml`, downloads the upstream `.dat` files into `.cache/` on the
first run, merges tracked overlays, compiles each artifact, and writes:

```text
dist/*.drb             release artifacts
dist/rules/*.rules     exact rule text each artifact came from
dist/rules.tar.gz      the audit trail as one archive
dist/sha256sums.txt    file checksums
dist/manifest.json     payload and source metadata
```

A successful build ends with an artifact listing. Do not commit `dist/` or
`.cache/`; both are generated and ignored.

## Preview the Install

The installer verifies checksums, asks `daer-drb` to decode every selected
artifact, then copies the files into `/var/lib/daer/rules`:

```bash
./install.sh --core --dry-run
```

`--core` selects the recommended production set:

- `geosite-category-ads-all.drb`
- `geoip-private.drb`
- `geoip-cn.drb`
- `geosite-cn.drb`
- `geosite-geolocation-!cn.drb`

Use `--dest DIR` for a staging directory. The dry run prints the exact install
commands and the configuration entries it will suggest.

## Install

Run the same command without `--dry-run`:

```bash
./install.sh --core
```

The script uses `sudo` only when the destination is not writable. Pass
`--no-sudo` in automation where an unexpected privilege escalation must fail
instead.

The install writes files but does not edit `/etc/daer/config.toml`. It prints
one `[[rule-set]]` table per installed artifact and a recommended `[routing]`
block.

## Declare the Providers

Merge the printed provider tables into the existing configuration. For the
core set, the generated names are:

```toml
[[rule-set]]
name = "geosite-category-ads-all"
type = "file"
path = "/var/lib/daer/rules/geosite-category-ads-all.drb"
format = "drb"

[[rule-set]]
name = "geoip-private"
type = "file"
path = "/var/lib/daer/rules/geoip-private.drb"
format = "drb"

[[rule-set]]
name = "geoip-cn"
type = "file"
path = "/var/lib/daer/rules/geoip-cn.drb"
format = "drb"

[[rule-set]]
name = "geosite-cn"
type = "file"
path = "/var/lib/daer/rules/geosite-cn.drb"
format = "drb"

[[rule-set]]
name = "geosite-geolocation-not-cn"
type = "file"
path = "/var/lib/daer/rules/geosite-geolocation-!cn.drb"
format = "drb"
```

Merge the routing lines into the single existing `[routing]` table. Keep IP
providers ahead of domain providers:

```toml
[routing]
rules = [
    "rule-set(geosite-category-ads-all) -> block",
    "rule-set(geoip-private) -> direct",
    "rule-set(geoip-cn) -> direct",
    "rule-set(geosite-cn) -> direct",
    "rule-set(geosite-geolocation-not-cn) -> proxy",
]
fallback = "proxy"
```

Provider names are local labels and must use the rule-expression name grammar
(`[A-Za-z0-9_./+-]`). The installer rewrites the `!` in `geolocation-!cn` to
`not-`, so the filename stays canonical and the provider name stays parseable.
`cn-sites` and `cn-ips` are also valid as long as every `rule-set(...)` matches
a declared `name`.

File providers have no `interval` and no background refresh. Replace a file and
reload the daemon.

## Validate and Reload

Always run the same loader the daemon uses:

```bash
sudo daer check -c /etc/daer/config.toml
sudo daer check --host -c /etc/daer/config.toml
daer route www.baidu.com --why -c /etc/daer/config.toml
sudo systemctl reload daer
```

A successful check names each provider and its loaded counts. A failed reload
leaves the running generation untouched.

## Next Steps

- Use [Install Artifacts into daer](../how-to/install-into-daer.md) for update
  and rollback procedures.
- Use [Author Overlays and Authored Sets](../how-to/author-rule-overlays.md) to
  add local rules before the next build.
- Read [Rule-Set Topology](../explanation/rule-set-topology.md) before declaring
  many small providers.
- Look up exact artifact names in the
  [Artifacts Reference](../reference/artifacts.md).
