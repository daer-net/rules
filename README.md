# rules

Pre-compiled **DRB** (`.drb`) rule sets for [`daer`](https://github.com/daer-net/daer), organized into **Geo / AdBlock / Service** tiers, built daily at **05:30 CST (21:30 UTC)** and published to GitHub Releases when rule content changes.

## Usage in `daer`

### Option 1: Remote HTTP (auto-refresh)

`daer` downloads, verifies, caches under `/var/cache/daer/rules`, and refreshes automatically:

```toml
schema = 6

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

[[rule-set]]
name = "geo-cn-ip"
type = "http"
url = "https://github.com/daer-net/rules/releases/latest/download/geo-cn-ip.drb"
format = "drb"
interval = "24h"

[[rule-set]]
name = "geo-cn-site"
type = "http"
url = "https://github.com/daer-net/rules/releases/latest/download/geo-cn-site.drb"
format = "drb"
interval = "24h"

[[rule-set]]
name = "svc-ai-cn-site"
type = "http"
url = "https://github.com/daer-net/rules/releases/latest/download/svc-ai-cn-site.drb"
format = "drb"
interval = "24h"

[routing]
default = "proxy"

[[routing.rule]]
match = "rule-set(adblock-allow)"
action = "direct"

[[routing.rule]]
match = "rule-set(adblock)"
action = "block"

[[routing.rule]]
match = "rule-set(svc-ai-cn-site, geo-cn-ip, geo-cn-site)"
action = "direct"
```

### Option 2: Local Files (`/var/lib/daer/rules`)

Auto-install from the latest GitHub Release (verifies checksums + `daer-drb inspect` and reloads `daer`):

```bash
./install.sh --release --core --reload
```

Or install from a local build (`./install.sh --core`), then declare file providers:

```toml
[[rule-set]]
name = "geo-cn-ip"
type = "file"
path = "/var/lib/daer/rules/geo-cn-ip.drb"
format = "drb"

[[rule-set]]
name = "geo-cn-site"
type = "file"
path = "/var/lib/daer/rules/geo-cn-site.drb"
format = "drb"
```

Validate and reload:

```bash
sudo daer check -c /etc/daer/config.toml
sudo systemctl reload daer
```

## Build & Install Locally

Three-stage pipeline (`fetch` → `normalize` → `pack`). Only Stage 3 (`pack`) requires `daer-drb`:

```bash
# 1. Build upstream compiler (once)
cargo build --release --manifest-path ../daer/Cargo.toml -p daer-drb --bin daer-drb

# 2. Run full 3-stage pipeline into dist/
./scripts/build.sh

# Useful flags:
./scripts/build.sh --offline           # reuse .cache/raw/ without network I/O
./scripts/build.sh --stage fetch       # Stage 1 only
./scripts/build.sh --stage normalize   # Stage 2 only (CRS v3 plain .rules)
./scripts/build.sh --stage pack        # Stage 3 only (compile + guards)

# 3. Install into /var/lib/daer/rules
./install.sh --core                    # recommended core sets
./install.sh                           # all built sets
```

## Published Artifacts

Release URL: `https://github.com/daer-net/rules/releases/latest/download/<file>`

- **Geo (`geo-*`)**: `geo-private-ip.drb`, `geo-private-site.drb`, `geo-cn-ip.drb`, `geo-cn-site.drb`, `geo-noncn-site.drb`
- **AdBlock (`adblock*`)**: `adblock.drb`, `adblock-allow.drb`
- **Service — Domains (`svc-*-site`)**: `svc-ai-site.drb`, `svc-openai-site.drb`, `svc-anthropic-site.drb`, `svc-ai-cn-site.drb`, `svc-google-site.drb`, `svc-apple-site.drb`, `svc-microsoft-site.drb`, `svc-github-site.drb`, `svc-telegram-site.drb`, `svc-twitter-site.drb`, `svc-netflix-site.drb`, `svc-spotify-site.drb`, `svc-steam-site.drb`
- **Service — IPs (`svc-*-ip`)**: `svc-telegram-ip.drb`, `svc-cloudflare-ip.drb`, `svc-google-ip.drb`, `svc-fastly-ip.drb`, `svc-netflix-ip.drb`, `svc-twitter-ip.drb`, `svc-meta-ip.drb`
- **Metadata**: `manifest.json`, `sha256sums.txt`, `rules.tar.gz` (exact CRS v3 source archive)

## Docs & License

- Architecture & ADR: [`docs/adr/0001-taxonomy-and-pipeline.md`](docs/adr/0001-taxonomy-and-pipeline.md), [`docs/index.md`](docs/index.md)
- License: [AGPL-3.0-only](LICENSE)
