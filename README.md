# drb-sets

Pre-compiled **DRB** (daer Rule Binary) rule sets for [`daer`](https://github.com/daeuniverse/daer),
published as GitHub Release assets and generated from upstream geodata plus a small tracked
authoring layer.

This repository is **data, a small authoring layer, and a pipeline**. It contains no DRB
encoder: the compiler is `crates/daer-drb` in the `daer` workspace (ADR-0014, ADR-0015),
invoked here as an external tool. That is the point — a published `.drb` cannot drift from
what `daer` itself reads, because there is only one implementation and it lives upstream.

Documentation starts at [`docs/index.md`](docs/index.md): a getting-started tutorial,
installation and authoring how-tos, the artifact and script references, and the pipeline
architecture.

The pipeline separates author intent, generated upstream data, and compiled output:

```text
rules/*.rules (tracked) ───────────────┐
                                       ├─▶ merge ─▶ daer-drb compile ─▶ GitHub Release
upstream .dat (CI only) ─▶ dat_to_rules ┘                              (.drb + audit rules)
```

Upstream `.dat` files and the generated base rules exist only on the CI runner. `.drb`
artifacts exist only as GitHub Release assets, so `git clone` and `git log` stay small.

```text
drb-sets/
├── LICENSE                     AGPL-3.0-only
├── install.sh                  verify -> install -> print configuration hints
├── config/
│   ├── geosite-tags.txt        which categories to publish
│   ├── geoip-tags.txt
│   └── rules.toml              per-tag source mode: upstream | overlay | authored
├── rules/                      tracked authoring layer
│   ├── README.md
│   ├── <kind>-<tag>.extra.rules    overlay additions
│   └── <kind>-<tag>.rules          fully authored rule sets
├── scripts/
│   └── build.sh                plan → generate → merge → compile → checksums
├── tools/
│   ├── dat_to_rules.py         unpacks .dat into Canonical Rule Source (.rules)
│   ├── make_rules.py           ad-hoc source -> one file or all configured files
│   ├── rule_plan.py            resolves upstream/overlay/authored per tag
│   ├── merge_rules.py          merges a generated base with a tracked overlay
│   ├── manifest.py             checksums, source hashes, artifact metadata
│   └── should_publish.py       skip a release when content is unchanged
├── docs/                       tutorials, how-tos, reference, architecture
├── dist/                       generated locally/CI, gitignored, never committed
│   ├── *.drb                   published DRB v2 artifacts
│   ├── rules/*.rules           the exact rules each artifact was compiled from
│   ├── rules.tar.gz            the same audit trail as one release asset
│   ├── sha256sums.txt
│   └── manifest.json
└── .github/workflows/
```

---

## Why DRB?

Legacy transparent proxies rely on Protobuf `.dat` files (`geosite.dat` / `geoip.dat`), which
require streaming varints, heap-allocating tens of thousands of strings, and executing runtime
sorting and CIDR merging at startup.

**DRB** ([ADR-0014](https://github.com/daeuniverse/daer/blob/main/docs/adr/0014-drb-rule-binary-and-providers.md))
shifts that work to compile time:

| Feature | Legacy `.dat` (Protobuf) | **DRB (`.drb`)** |
| :--- | :--- | :--- |
| **Startup Latency** | 100ms – 500ms CPU burst | **< 0.01ms (Instantaneous ingestion)** |
| **IP Interval Merging** | Done at runtime on every start | **Pre-merged contiguous memory arrays** |
| **IP Lookup Algorithm** | Linear walk / Slow Trie | **Binary search on contiguous memory (Cache-friendly)** |
| **Domain Lookup** | Linear scan or deep Tree walk | **Reverse label walk + Multi-pattern Aho-Corasick** |
| **Hot-Path Allocations**| Frequent allocations | **Strictly 0 heap allocations** |
| **eBPF Offload** | Requires manual translation | **Native LPM trie encoding compatible** |
| **Integrity Guard** | None / basic Protobuf tag check | **Mandatory SHA-256 cryptographic checksum** |

---

## Quick Start: Using in `daer.toml`

> The `releases/latest/download/...` URLs below only resolve after CI has published a
> release. If they return 404, build locally and use the file-backed `[[rule-set]]` form in
> [Installing a Local Build](#installing-a-local-build).

Declare remote HTTP rule sets in your `daer.toml`. `daer` will download, verify, cache
under `/var/cache/daer/rules` (the systemd unit sets `DAER_RULE_CACHE_DIR`), and refresh
every 24 hours:

```toml
schema = 2

# 1. Domestic bypass rule sets
[[rule-set]]
name = "geosite-cn"
type = "http"
url = "https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-cn.drb"
format = "drb"
interval = "24h"

[[rule-set]]
name = "geoip-cn"
type = "http"
url = "https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-cn.drb"
format = "drb"
interval = "24h"

# 2. Ad blocking rule set
[[rule-set]]
name = "geosite-ads"
type = "http"
url = "https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-category-ads-all.drb"
format = "drb"
interval = "24h"

# 3. AI services
[[rule-set]]
name = "geosite-ai"
type = "http"
url = "https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-openai.drb"
format = "drb"
interval = "24h"

[routing]
rules = [
    # Block ads immediately
    "rule-set(geosite-ads) -> block",

    # Route AI to proxy group
    "rule-set(geosite-ai) -> proxy",

    # Domestic traffic: pure-IP first, then domains
    "rule-set(geoip-cn) -> direct",
    "rule-set(geosite-cn) -> direct",
]
fallback = "proxy"
```

---

## Available Artifacts

Everything below is built daily at **02:00 UTC** and published as GitHub Release assets when the
rule content changes. The tables are the contract: `config/geosite-tags.txt`,
`config/geoip-tags.txt`, and `config/rules.toml` are the source of truth, and a tag absent
upstream **fails the build** rather than disappearing from a release.

`releases/latest/download/<name>` always resolves to the newest release. For a reproducible pin,
use `releases/download/release-<date>-<run>/<name>`.

### Domain Rule Sets (`geosite-*.drb`)

| Name | Release URL |
| :--- | :--- |
| `geosite-cn.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-cn.drb` |
| `geosite-apple.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-apple.drb` |
| `geosite-google.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-google.drb` |
| `geosite-microsoft.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-microsoft.drb` |
| `geosite-openai.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-openai.drb` |
| `geosite-anthropic.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-anthropic.drb` |
| `geosite-github.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-github.drb` |
| `geosite-telegram.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-telegram.drb` |
| `geosite-twitter.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-twitter.drb` |
| `geosite-netflix.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-netflix.drb` |
| `geosite-spotify.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-spotify.drb` |
| `geosite-steam.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-steam.drb` |
| `geosite-private.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-private.drb` |
| `geosite-geolocation-!cn.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-geolocation-!cn.drb` |
| `geosite-category-ads-all.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geosite-category-ads-all.drb` |

### IP Rule Sets (`geoip-*.drb`)

| Name | Release URL |
| :--- | :--- |
| `geoip-cn.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-cn.drb` |
| `geoip-private.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-private.drb` |
| `geoip-telegram.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-telegram.drb` |
| `geoip-twitter.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-twitter.drb` |
| `geoip-facebook.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-facebook.drb` |
| `geoip-google.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-google.drb` |
| `geoip-netflix.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-netflix.drb` |
| `geoip-cloudflare.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-cloudflare.drb` |
| `geoip-fastly.drb` | `https://github.com/daeuniverse/drb-sets/releases/latest/download/geoip-fastly.drb` |

`apple`, `amazon` and `microsoft` have no `geoip-*` artifact: the upstream geodata does not
carry them as IP categories. Publishing an empty or country-derived stand-in would route
traffic the data never named, so they are deliberately omitted.

A tag can appear in both tables. For example, `geosite-google.drb` contains only Google
domains, while `geoip-google.drb` contains only Google IP prefixes. They are different
artifacts, not duplicates; `daer` declares them as separate providers.

Keep them separate for the standard set. A combined provider containing both IP and domain
rules is deferred to the userspace path because of its domain half, so its IP matches lose
the kernel fast path. A mixed artifact is appropriate only for an isolated enterprise set
that needs one atomic update and accepts that deferral (ADR-0036).

No raw-GitHub mirror column is listed, because a second URL is a second contract to keep
correct. Use the GitHub Release URL; it is the one CI verifies.

---

## Integrity and Change Detection

`dist/manifest.json` records two hashes per artifact, plus the upstream sources used:

| Field | Changes when | Use it for |
| :--- | :--- | :--- |
| `sha256` | any rebuild | verifying the bytes you downloaded |
| `content_sha256` | the rule set changed | deciding whether an update is real |
| `sources[].sha256` | an upstream `.dat` changed | tracing a release to its input data |

DRB v2 is deterministic: a rebuild of unchanged upstream data produces byte-identical
artifacts, so `sha256` is stable for the same inputs. `content_sha256` is the payload
checksum — it is what `daer-drb inspect` prints, and it changes when the rule set changes.

```bash
# Is this a real update?
curl -fsSL https://github.com/daeuniverse/drb-sets/releases/latest/download/manifest.json \
  | python3 -c 'import json,sys; m=json.load(sys.stdin); \
      print({a["file"]: a["content_sha256"][:12] for a in m["artifacts"]})'
```

`sha256sums.txt` covers the files themselves, for conventional verification.

---

## Building Locally

The compiler is not built here. Point at the `daer` checkout:

```bash
# 1. Check out daer as a sibling directory
git clone https://github.com/daeuniverse/daer.git
git clone <this repo> drb-sets
ls          # daer/  drb-sets/

# 2. Build the upstream compiler
cargo build --release --manifest-path daer/Cargo.toml --bin daer-drb

# 3. Run the pipeline
cd drb-sets
DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

The same command runs in CI. `scripts/build.sh` reads `config/rules.toml`, generates upstream
bases into `.cache/`, merges tracked overlays, compiles with `daer-drb`, and writes `dist/`.
Nothing under `dist/` or `.cache/` is committed.

### Installing a Local Build

A local `dist/` is not a published release. To use it on the same host, install the
artifacts into daer's operator-managed rule directory. The installer verifies
`sha256sums.txt`, asks `daer-drb inspect` to decode every selected artifact, copies them to
`/var/lib/daer/rules`, and prints the `[[rule-set]]` entries to declare:

```bash
# Preview the recommended production set.
./install.sh --core --dry-run

# Install it. The script uses sudo only when the destination is not writable.
./install.sh --core
```

The manual equivalent is the same `install` operation:

```bash
sudo install -d -m 0755 /var/lib/daer/rules
sudo install -m 0644 dist/geosite-cn.drb dist/geoip-cn.drb /var/lib/daer/rules/
```

Then declare file providers in `/etc/daer/config.toml` and reload the daemon:

```toml
[[rule-set]]
name = "cn-sites"
type = "file"
path = "/var/lib/daer/rules/geosite-cn.drb"
format = "drb"

[[rule-set]]
name = "cn-ips"
type = "file"
path = "/var/lib/daer/rules/geoip-cn.drb"
format = "drb"

[routing]
rules = [
    "rule-set(cn-ips) -> direct",
    "rule-set(cn-sites) -> direct",
]
fallback = "proxy"
```

```bash
sudo daer check -c /etc/daer/config.toml
sudo systemctl reload daer
```

A file provider is read at load time and on `SIGHUP`; it has no background refresh, so copy
new artifacts and reload explicitly. The full procedure, including verification and
rollback, is in the daer operator guide `docs/how-to/drb-sets-manual-install.md`, and in
[`docs/how-to/install-into-daer.md`](docs/how-to/install-into-daer.md).

### Inspecting one category

```bash
# Unpack one upstream category into Canonical Rule Source text:
python3 tools/dat_to_rules.py \
    --kind geosite --dat .cache/geosite.dat --code google -o /tmp/google.rules
$EDITOR /tmp/google.rules
../daer/target/release/daer-drb compile /tmp/google.rules -o /tmp/geosite-google.drb
```

The text form is Canonical Rule Source (CRS v3, ADR-0045):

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

A bare `domain` is a suffix, `.domain` matches subdomains only, and `=domain` is an exact
match. IP entries are bare CIDRs, hosts, or `start..end` ranges; the legacy `ip:` prefix and
`-` ranges are retired. Comments start with `#`. Provenance tags such as `@cn` are not part
of CRS and are rejected by the parser.

To make a category yours, either append a tracked overlay or replace it with a fully authored
file — see [`rules/README.md`](rules/README.md):

```toml
# config/rules.toml
[rules.geosite.google]
mode = "overlay"
overlay = "rules/geosite-google.extra.rules"

[rules.geoip.private]
mode = "authored"
file = "rules/geoip-private.rules"
```

### Producing one file or all files

`tools/make_rules.py` turns sources into reviewable `.rules` text without compiling
everything:

```bash
# One site category -> one file.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --select geosite:cn -o /tmp/geosite-cn.rules

# Site + IP + user additions -> one mixed file.
python3 tools/make_rules.py \
    --geosite .cache/geosite.dat --geoip .cache/geoip.dat \
    --select geosite:cn --select geoip:cn \
    --extra rules/company.extra.rules --name company-cn \
    -o /tmp/company-cn.rules

# Every configured artifact -> one file per artifact.
python3 tools/make_rules.py --all --output-dir /tmp/rules
```

`--all` honors `config/rules.toml` (`upstream`, `overlay`, `authored`). The tool writes
`.rules` text only; compile a result with `daer-drb compile`, or use `scripts/build.sh`
when you want the release artifacts.

The text form carries patterns only. `@attribute` provenance tags are not part of CRS and
are rejected by the parser; `dat_to_rules.py` ignores the upstream attribute fields when
unpacking a `.dat` file.

`scripts/build.sh` auto-discovers `../daer/target/{release,debug}/daer-drb`, and refuses any
binary that does not identify itself as `daer-drb`. Compiled artifacts, the exact rule text
they came from, `rules.tar.gz`, `sha256sums.txt` and `manifest.json` are written to `./dist/`.

Useful environment variables:

| Variable | Purpose |
| :--- | :--- |
| `DAER_DRB` | path to the upstream compiler (else auto-discovered) |
| `DAER_DIR` | root of the `daer` checkout (default `../daer`) |
| `GEOSITE_DAT`, `GEOIP_DAT` | use existing `.dat` files instead of downloading |
| `ALLOW_MISSING` | comma-separated tags permitted to be absent upstream |

## Changing the Published Set

1. Add or remove the tag in `config/geosite-tags.txt` or `config/geoip-tags.txt`.
2. Choose its source in `config/rules.toml`: `upstream`, `overlay`, or `authored`.
3. For `overlay`/`authored`, add the tracked file under `rules/` (see `rules/README.md`).
4. Update the tables above, since they are the user-facing contract.
5. Run `./scripts/build.sh`, inspect `dist/rules/`, and commit only the source changes.

CI publishes the `.drb` files as GitHub Release assets when `content_sha256` changes. Do not
commit `dist/`: the repository stays small, and release assets are not part of Git history.

Keep the set coarse-grained. [ADR-0019](https://github.com/daeuniverse/daer/blob/main/docs/adr/0019-rule-asset-topology-and-lookup-mechanics.md)
argues that a provider per outbound action keeps lookup sets cache-resident, and that thousands
of tiny providers defeat it. Add a tag when an operator needs a distinct routing decision, not
because the upstream file happens to contain it.

If a rule set needs to be *edited* — merged from several sources, given extra domains — put the
edit in `rules/` as an overlay or an authored file. This repository does not post-process
binaries: doing so would mean parsing DRB here, which is exactly the duplication this layout
exists to prevent.

---

## License

This repository is licensed under the
[GNU Affero General Public License v3.0 only](LICENSE).
