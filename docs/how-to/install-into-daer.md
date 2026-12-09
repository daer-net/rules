# Installing into `daer`

`daer` supports two ways to consume `.drb` rule sets (`schema = 6`).

## 1. Remote HTTP Providers (Recommended)

`daer` downloads, verifies, caches under `/var/cache/daer/rules`, and refreshes automatically:

```toml
[[rule-set]]
name = "adblock-allow"
type = "http"
url = "https://github.com/daer-net/rules/releases/latest/download/adblock-allow.drb"
format = "drb"
interval = "24h"

[[rule-set]]
name = "adblock"
type = "http"
url = "https://github.com/daer-net/rules/releases/latest/download/adblock.drb"
format = "drb"
interval = "24h"
```

## 2. Local Files under `/var/lib/daer/rules`

`daer` does not scan `/var/lib/daer/rules`; declare only the sets you reference in `/etc/daer/config.toml`.

### Automated Install from GitHub Release

```bash
# Download latest release, verify sha256sums + daer-drb inspect, install to /var/lib/daer/rules,
# run `daer check`, and reload daer:
./install.sh --release --core --reload

# Pin a specific release tag or custom repo:
./install.sh --release release-2026.12.09-42 --repo daer-net/rules geo-cn-ip geo-cn-site --reload
```

### Install from a Local Build

```bash
./scripts/build.sh
./install.sh --core --reload
```

### Routing Order (`schema = 6`)

Always place `adblock-allow` before `adblock` so upstream `@@` exceptions override broad blocks:

```toml
[routing]
default = "proxy"

[[routing.rule]]
match = "rule-set(adblock-allow)"
action = "direct"

[[routing.rule]]
match = "rule-set(adblock)"
action = "block"

[[routing.rule]]
match = "rule-set(geo-private-ip, geo-cn-ip, geo-cn-site)"
action = "direct"
```

Validate and test a decision:

```bash
sudo daer check -c /etc/daer/config.toml
daer route -c /etc/daer/config.toml 1.1.1.1 --domain www.baidu.com --why
```
