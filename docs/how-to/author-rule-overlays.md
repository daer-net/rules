# Author Overlays and Authored Sets

The upstream geodata is the base, but not every operator wants it unchanged.
`config/rules.toml` chooses one of three source modes per tag:

| Mode | Source | Use it when |
|------|--------|-------------|
| `upstream` | The full upstream category | Upstream data is already what you want |
| `overlay` | Upstream category plus a tracked addition file | You need a few local domains or prefixes |
| `authored` | One tracked file, no upstream lookup | You own the complete set |

The tag itself is still declared in `config/geosite-tags.txt` or
`config/geoip-tags.txt`; `rules.toml` only selects where its rules come from.

## Rules Are Canonical Rule Source

Tracked files use Canonical Rule Source (CRS v3). A file may start with
frontmatter carrying the set name, followed by one rule per line:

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
| `example.com` | suffix match, including subdomains |
| `.example.com` | subdomains only |
| `=example.com` | exact host only |
| `# comment` | ignored |

The legacy `ip:` prefix and `-` ranges are retired. `keyword:` and `regex:` are
not part of CRS and are rejected; expand those patterns into concrete names
before compiling. Provenance tags such as `@cn` are also rejected.

See the tracked [rules README](../../rules/README.md) for the authoring layer's
own contract.

## Add an Overlay

Opt a tag into overlay mode:

```toml
# config/rules.toml
[rules.geosite.cn]
mode = "overlay"
overlay = "rules/geosite-cn.extra.rules"
```

Create `rules/geosite-cn.extra.rules` with only the additions. Frontmatter is
optional because the overlay is merged into the generated set:

```text
# Maintainer additions for geosite-cn.
=login.example.com
example.org
203.0.113.0/24
```

Build normally:

```bash
./scripts/build.sh
```

`tools/merge_rules.py` produces one CRS file containing one frontmatter
block, the upstream base, and the overlay. It preserves comments and removes
duplicate rule lines; the compiler performs the real normalization.

## Replace a Set

Use authored mode when the upstream category should not contribute anything:

```toml
# config/rules.toml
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
```

The build copies this file, compiles it, and writes
`dist/geoip-private.drb`. No upstream category is read for that tag, so a
missing upstream entry is irrelevant.

## Keep the Topology Deliberate

An overlay is a way to edit one artifact, not to combine unrelated artifacts.
Do not merge `geosite-cn` and `geoip-cn` into one mixed file for the standard
set: `daer` keeps the IP and domain pipelines distinct so IP rules remain
eligible for the kernel fast path.

A single mixed IP-and-domain artifact is reasonable only for an isolated
enterprise set that needs one atomic update and accepts userspace deferral for
its domain half.

## Validate Before Building

```bash
python3 tools/rule_plan.py
python3 tools/make_rules.py --all --output-dir /tmp/rules
```

`rule_plan.py` checks that every declared tag has a valid mode and that every
overlay or authored file exists. `make_rules.py --all` writes the resulting
text for review without compiling.

After a full build, inspect the audit copy:

```bash
diff -u /tmp/rules/geosite-cn.rules dist/rules/geosite-cn.rules
```

## Common Mistakes

| Mistake | Result |
|---------|--------|
| Putting an `overlay` key on an `authored` entry | `rule_plan.py` rejects the combination |
| Naming a tag only in `rules.toml` | The tag is not published; it must also be in `config/*-tags.txt` |
| Writing `ip:1.2.3.4` or `10.0.0.1-10.0.0.9` | CRS v3 parser rejects the retired syntax |
| Using `keyword:` or `regex:` | Not part of CRS; expand to concrete patterns |
| Editing `dist/rules/*.rules` | It is regenerated on every build; edit `rules/` instead |
| Committing `dist/` | Generated artifacts belong in releases, not Git history |
