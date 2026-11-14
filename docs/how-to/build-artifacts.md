# Build the Artifacts

`scripts/build.sh` runs the whole pipeline: plan the tag set, download or reuse
upstream geodata, generate Canonical Rule Source, merge tracked overlays,
compile with the upstream `daer-drb`, and write checksums plus the manifest.

## 1. Build the Compiler

The pipeline consumes the compiler; it does not build one:

```bash
cargo build --release --locked \
    --manifest-path ../daer/Cargo.toml --bin daer-drb
```

`scripts/build.sh` auto-discovers `../daer/target/release/daer-drb`, then
`../daer/target/debug/daer-drb`, then `daer-drb` on `PATH`. Point it explicitly
when the checkout is elsewhere:

```bash
DAER_DRB=/path/to/daer-drb ./scripts/build.sh
# or
DAER_DIR=/srv/src/daer ./scripts/build.sh
```

The binary must answer `--version` with `daer-drb <version>`.

## 2. Validate the Source Plan

Run the plan resolver before a full build when editing tag policy:

```bash
python3 tools/rule_plan.py
```

It prints one tab-separated line per artifact:

```text
geosite	cn	upstream
geoip	private	authored	/srv/src/drb-sets/rules/geoip-private.rules
```

Errors are deliberate: an unknown mode, an undeclared tag, a missing tracked
file, or a duplicate tag fails here instead of producing a partial release.

## 3. Run the Pipeline

```bash
DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

The first run downloads the upstream files into `.cache/`:

```text
https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat
https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geoip.dat
```

Later runs reuse the cache. To pin inputs, pass existing files:

```bash
GEOSITE_DAT=/data/geo/geosite.dat \
GEOIP_DAT=/data/geo/geoip.dat \
DAER_DRB=../daer/target/release/daer-drb \
./scripts/build.sh
```

The build refuses to publish an empty artifact or a tag that is absent upstream.
`ALLOW_MISSING` is an explicit escape hatch for a genuinely retired tag:

```bash
ALLOW_MISSING=google,netflix ./scripts/build.sh
```

Use it only with a matching change to the tag policy or an explanation of why
the upstream omission is expected.

## 4. Inspect the Output

```bash
ls -lh dist
sha256sum -c dist/sha256sums.txt
for artifact in dist/*.drb; do
    ../daer/target/release/daer-drb inspect "$artifact" >/dev/null
done
```

`dist/rules/<name>.rules` is the exact text each artifact was compiled from.
Keep it for audit; do not declare it as a provider unless you deliberately want
a text provider.

## 5. Install Locally

Use the installer rather than copying by hand:

```bash
./install.sh --core
```

See [Install Artifacts into daer](install-into-daer.md) for the destination
contract, configuration entries, and rollback.

## Common Failures

| Symptom | Cause and fix |
|---------|---------------|
| `daer-drb not found` | Build the sibling compiler, set `DAER_DRB`, or set `DAER_DIR` |
| `not the upstream DRB producer` | The candidate is another binary; point at `../daer/target/release/daer-drb` |
| `tag ... not found in` | The upstream file retired a tag; remove it from the tag list or use `ALLOW_MISSING` deliberately |
| `compiled to an empty rule set` | The upstream category exists but is empty; do not publish a file that routes nothing |
| Download fails | Place `.dat` files under `.cache/` or pass `GEOSITE_DAT` / `GEOIP_DAT` |
| Overlay merged twice | Only `build.sh` merges; `merge_rules.py` is the implementation, not an extra step |
