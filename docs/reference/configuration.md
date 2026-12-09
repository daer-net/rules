# Pipeline & Configuration Reference

## `config/sources.toml`

Registers every remote upstream source fetched in Stage 1 (`tools/fetch.py`):

```toml
[sources.<id>]
adapter = "v2fly" | "dnsmasq" | "cidr" | "adblock" | "json_ip"
url = "https://..."
file = "<flat-filename-in-.cache/raw/>"
schema = "google" | "fastly" | "ipverse"   # required only when adapter = "json_ip"
```

Every registered source must be referenced by at least one set; unused sources fail `tools/plan.py`.

## `config/sets/{geo,adblock,service}.toml`

Declares published artifacts (`<name>.drb`):

```toml
[sets.<name>]
kind = "domain" | "ip"
sources = [
  { source = "v2fly", select = "cn" },
  { source = "hagezi-multi", mode = "block" },
  { file = "rules/service/ai-cn.rules" },
]
must_match = ["example.com"]         # optional canary assertions (daer-drb test)
must_not_match = ["other.com"]       # optional negative canary assertions
max_drop_ratio = 0.50                # optional volume-drop threshold (default 0.50)
```

Naming prefixes are enforced by `tools/plan.py`:
- `geo.toml` → `geo-*`
- `adblock.toml` → `adblock*`
- `service.toml` → `svc-*`

## `scripts/build.sh`

| Command | Behavior |
| :--- | :--- |
| `./scripts/build.sh` | Run Stage 1 (fetch) → Stage 2 (normalize) → Stage 3 (pack + guards). |
| `./scripts/build.sh --refresh` | Force re-download of all upstream sources in Stage 1. |
| `./scripts/build.sh --offline` | Skip network I/O; require cached `.cache/raw/*`. |
| `./scripts/build.sh --stage fetch` | Run Stage 1 only (no `daer-drb` required). |
| `./scripts/build.sh --stage normalize` | Run Stage 2 only (writes `dist/rules/*.rules`, no `daer-drb` required). |
| `./scripts/build.sh --stage pack` | Run Stage 3 only (requires `daer-drb`). |

## Testing & Verification

```bash
python3 -m unittest discover -s tests -v
python3 tools/plan.py
```

## `dist/manifest.json`

Records `generated_at`, `generated_by` (`daer-drb --version`), `sources[]` (URL, filename, SHA-256, byte size), and `artifacts[]` (`file`, `name`, `sha256`, `content_sha256`, `size`, `v4_intervals`, `v6_intervals`, `domain_patterns`).
`tools/should_publish.py` compares `content_sha256` against the latest GitHub Release to skip no-op releases.
