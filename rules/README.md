# Tracked Rules (`rules/`)

Local Canonical Rule Source (CRS v3) files, organized by the same three-tier taxonomy as `config/sets/`:

- `rules/geo/` — geographic and private/reserved ranges (e.g., `private-ip.rules`)
- `rules/adblock/` — baseline allowlist / local adblock overrides
- `rules/service/` — hand-authored service sets (e.g., `ai-cn.rules`) and lightweight overlays

## CRS v3 Syntax

```text
---
name: <set-name>
---

192.0.2.0/24
2001:db8::/32
example.com        # suffix (self and subdomains)
.example.com       # subdomains only
=exact.example     # exact match
```

Comments start with `#`. `keyword:`, `regex:`, and `@attribute` tags are not part of CRS v3 and are rejected.
