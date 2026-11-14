# Build and Run

This is the contributor view of the pipeline: how to produce artifacts, verify
them, and stage an install without touching a production host.

## Full Build

```bash
cargo build --release --locked \
    --manifest-path ../daer/Cargo.toml --bin daer-drb

DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

`build.sh` performs:

1. `rule_plan.py` resolves every declared tag to `upstream`, `overlay`, or
   `authored`;
2. upstream `.dat` files are downloaded to `.cache/` if absent;
3. `dat_to_rules.py` generates base rules for non-authored tags;
4. `merge_rules.py` appends tracked overlays;
5. `daer-drb compile` writes each artifact;
6. `inspect` rejects an empty artifact;
7. `sha256sums.txt`, `manifest.json`, and `rules.tar.gz` are written.

The build is incremental only in the sense that `.cache/` avoids a download. It
regenerates every artifact on each run.

## Offline Build

```bash
GEOSITE_DAT=/data/geo/geosite.dat \
GEOIP_DAT=/data/geo/geoip.dat \
DAER_DRB=../daer/target/release/daer-drb \
./scripts/build.sh
```

`GEOSITE_DAT` and `GEOIP_DAT` must be readable files. The build does not fall
back to a download when an explicit path is missing; it fails.

## Review the Plan

```bash
python3 tools/rule_plan.py
```

Each row is `kind`, `tag`, `mode`, and absolute source path. Check this output
before a build when changing `config/rules.toml`; it is cheaper than a full
compile and catches policy errors early.

## Review the Rules

```bash
python3 tools/make_rules.py --all --output-dir /tmp/rules-text
```

This emits one CRS file per artifact without compiling. Use it to review a
large upstream regeneration or a new overlay. For one category:

```bash
python3 tools/dat_to_rules.py --kind geosite --dat .cache/geosite.dat \
    --code google -o /tmp/google.rules
```

## Verify

```bash
(cd dist && sha256sum -c sha256sums.txt)

for artifact in dist/*.drb; do
    ../daer/target/release/daer-drb inspect "$artifact" >/dev/null
done

for artifact in dist/*.drb; do
    name="$(basename "$artifact" .drb)"
    ../daer/target/release/daer-drb decompile "$artifact" \
        -o "/tmp/${name}.rules"
    ../daer/target/release/daer-drb compile "/tmp/${name}.rules" \
        -o "/tmp/${name}.drb"
    cmp "$artifact" "/tmp/${name}.drb"
done
```

The round trip must be byte-identical. If it is not, the compiler revision or
the input text is not what the build thought it was.

## Stage an Install

```bash
rm -rf /tmp/daer-rules
./install.sh --core \
    --dest /tmp/daer-rules --no-sudo
find /tmp/daer-rules -maxdepth 1 -type f -printf '%f %m\n'
```

The dry run prints the exact `install` invocation. The real run verifies
checksums and decodes every selected artifact before copying it.

## Test the Installer's Failure Paths

A few checks are worth running when changing the installer:

```bash
# Missing artifact.
./install.sh does-not-exist --dry-run || true

# Unwritable destination without privilege escalation.
./install.sh --dest /root/drb-sets-test \
    --no-sudo --dry-run || true

# Unknown option.
./install.sh --not-an-option || true
```

Each must fail with a clear message and must not write anything.

## Run the CI-Shaped Checks

```bash
test ! -e Cargo.toml && test ! -d src
python3 tools/rule_plan.py

python3 -m py_compile \
    tools/dat_to_rules.py \
    tools/make_rules.py \
    tools/manifest.py \
    tools/merge_rules.py \
    tools/rule_plan.py \
    tools/should_publish.py

shellcheck install.sh scripts/build.sh
```

The workflow additionally exercises overlay and authored modes in a temporary
copy, refuses an unknown upstream tag, and makes an ad-hoc file with
`make_rules.py`.

## Common Failures

| Symptom | Meaning |
|---------|---------|
| `tag ... not found in` | The upstream source retired a tag; update policy or `ALLOW_MISSING` |
| `compiled to an empty rule set` | The category exists but has no rules; do not publish |
| `does not round-trip` | Compiler or input changed during verification |
| `not the upstream DRB producer` | `DAER_DRB` points at something other than `daer-drb` |
| `no artifacts to checksum` | The build failed before producing `.drb` files |
| `manifest/files disagree` | `dist/` is stale; rebuild from a clean output |
