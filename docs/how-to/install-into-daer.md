# Install Artifacts into daer

This guide installs compiled `.drb` files into daer's supported
operator-managed rule directory and wires them into
`/etc/daer/config.toml` as file providers. Use it for an offline host, a
reproducible pin, or a local build that is not a published release.

## Path Contract

daer separates configuration, data, and disposable cache:

| Content | Path |
|---------|------|
| Configuration | `/etc/daer/config.toml` |
| Local rule files (`.drb` or `.rules`) | `/var/lib/daer/rules/` |
| HTTP provider cache | `/var/cache/daer/rules/` |

Do not put `.drb` files under `/etc/daer` just because the configuration lives
there. A relative `path` resolves against the configuration directory, so an
absolute path is easier to audit.

The daemon does not scan `/var/lib/daer/rules`. Installing an unused artifact is
harmless, but only a file named by a `[[rule-set]]` entry is loaded.

## Recommended Install

Build `dist/` first, then run:

```bash
./install.sh --core
```

`--core` installs the five recommended production sets:

```text
geosite-category-ads-all.drb
geoip-private.drb
geoip-cn.drb
geosite-cn.drb
geosite-geolocation-!cn.drb
```

To install every artifact in `dist/`:

```bash
./install.sh
```

To install selected sets:

```bash
./install.sh geosite-cn geoip-cn
```

The installer:

1. reads `dist/sha256sums.txt` and verifies the files;
2. resolves `daer-drb` and runs `inspect` on every selected artifact;
3. creates `/var/lib/daer/rules` with mode `0755` and installs files as `0644`;
4. prints provider tables and a routing hint.

It uses `sudo` only if the destination is not writable. A dry run performs the
same checks and prints the commands without writing:

```bash
./install.sh --core --dry-run
```

For a staging tree or a package build, override the destination and suppress
privilege escalation:

```bash
./install.sh --core \
    --dest /tmp/daer-rules --no-sudo
```

Skip the decode check only when `daer-drb` is genuinely unavailable:

```bash
./install.sh --core --no-verify
```

An artifact that the daemon cannot decode must not be installed. Prefer building
the compiler over using `--no-verify`.

## Manual Install

The installer is a convenience around the same operations:

```bash
sudo install -d -m 0755 /var/lib/daer/rules
sudo install -m 0644 \
    dist/geosite-cn.drb \
    dist/geoip-cn.drb \
    /var/lib/daer/rules/
```

To copy the whole release:

```bash
sudo install -m 0644 dist/*.drb /var/lib/daer/rules/
```

Do not install `manifest.json`, `sha256sums.txt`, or `rules.tar.gz` into the
rule directory; they are release metadata, not provider inputs.

## Declare File Providers

Add one `[[rule-set]]` per artifact used by a routing rule. The printed names
are suggestions; any unique local label works as long as `rule-set(...)` uses
the same name. Current `daer` keeps `[[rule-provider]]` as a compatibility
alias, but `[[rule-set]]` is the canonical spelling. An older daer build that
predates the rename may accept only `[[rule-provider]]`; upgrade it or use that
spelling there.

```toml
schema = 2

# Keep existing [global], [[node]], [[group]], and [[election]] blocks.

[[rule-set]]
name = "ads"
type = "file"
path = "/var/lib/daer/rules/geosite-category-ads-all.drb"
format = "drb"

[[rule-set]]
name = "private-ips"
type = "file"
path = "/var/lib/daer/rules/geoip-private.drb"
format = "drb"

[[rule-set]]
name = "cn-ips"
type = "file"
path = "/var/lib/daer/rules/geoip-cn.drb"
format = "drb"

[[rule-set]]
name = "cn-sites"
type = "file"
path = "/var/lib/daer/rules/geosite-cn.drb"
format = "drb"

[[rule-set]]
name = "gfw-sites"
type = "file"
path = "/var/lib/daer/rules/geosite-geolocation-!cn.drb"
format = "drb"
```

Merge the routing lines into the existing `[routing]` table. Do not add a second
`[routing]` table or a second `schema` line.

```toml
[routing]
rules = [
    "rule-set(ads) -> block",
    "rule-set(private-ips) -> direct",
    "rule-set(cn-ips) -> direct",
    "rule-set(cn-sites) -> direct",
    "rule-set(gfw-sites) -> proxy",
]
fallback = "proxy"
```

`proxy` must be an election name in the same configuration. If the election is
called something else, use that name.

File providers reject `interval`; there is no background refresh. An HTTP
provider would use `type = "http"`, `url`, and `interval`, but that is a
different deployment mode and not what this installer writes.

## Validate and Reload

```bash
sudo daer check -c /etc/daer/config.toml
sudo daer check --host -c /etc/daer/config.toml
daer route www.baidu.com --why -c /etc/daer/config.toml
daer route 114.114.114.114:443 --why -c /etc/daer/config.toml
sudo systemctl reload daer
```

`daer check` names every provider and its loaded interval and domain counts. A
failed reload keeps the running generation, so a bad file or a typo cannot
replace a working policy.

If the service is not managed by systemd, send `SIGHUP` to the daemon instead of
running `systemctl reload`.

## Update

Build or download new artifacts, verify them, then replace the files and
reload:

```bash
./scripts/build.sh
./install.sh --core
sudo systemctl reload daer
```

Take a backup first when the host has no other rollback path:

```bash
sudo cp -a /var/lib/daer/rules \
    "/var/lib/daer/rules.bak-$(date +%Y%m%d-%H%M%S)"
```

DRB v2 is deterministic: rebuilding unchanged rule text produces identical
bytes, so an update is real only when `content_sha256` in `manifest.json`
changes. See [Manifest Reference](../reference/manifest.md).

## Roll Back

Restore the previous files and reload:

```bash
sudo cp -a /var/lib/daer/rules.bak-20260101-120000/. /var/lib/daer/rules/
sudo systemctl reload daer
```

Run `daer check` before the reload when the restored files came from another
compiler revision.

## Troubleshooting

| Symptom | Cause and fix |
|---------|---------------|
| `artifact directory not found` | Run `./scripts/build.sh` first, or set `DIST_DIR` |
| `artifact not found` | The selected tag is not in `dist/`; check `dist/manifest.json` |
| `does not decode with ...` | The file is truncated, stale, or from a different compiler; rebuild and reverify |
| `cannot read its path` | The path is wrong or the file was not installed; use an absolute path |
| `interval` rejected on a file provider | Remove `interval`; replace the file and reload |
| An artifact is never matched | Check that its provider name appears in a `rule-set(...)` rule |
| `daer check` fails after editing | Fix the configuration; the running generation is unchanged |
| Traffic is unchanged after reload | Check `journalctl -u daer -b` for the provider counts and datapath attachment |
