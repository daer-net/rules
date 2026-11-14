# Verify a Build and Publish a Release

A release is a set of bytes that a daer host will read as policy. Verify the
bytes and the audit trail before publishing, not after.

## 1. Verify the Release Files

```bash
cd dist
sha256sum -c sha256sums.txt
```

The file checksums cover every `.drb` plus `rules.tar.gz`. They answer "are
these the bytes the build wrote", not "did the rule content change".

## 2. Decode Every Artifact

Run the same reader the daemon uses:

```bash
for artifact in dist/*.drb; do
    ../daer/target/release/daer-drb inspect "$artifact" >/dev/null
done
echo "all artifacts decode"
```

An artifact that fails `inspect` must not be published. Common causes are a
truncated copy, a stale `.dat` input, or a compiler from a different `daer`
revision.

If the installer is available, its dry run performs this check too:

```bash
./install.sh --core --dest /tmp/check --no-sudo --dry-run
```

## 3. Prove the Round Trip

DRB v2 is deterministic. Decompiling an artifact and recompiling it must
produce byte-identical output:

```bash
set -euo pipefail
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

for artifact in dist/*.drb; do
    name="$(basename "$artifact" .drb)"
    ../daer/target/release/daer-drb decompile "$artifact" \
        -o "$scratch/$name.rules"
    ../daer/target/release/daer-drb compile "$scratch/$name.rules" \
        -o "$scratch/$name.drb"
    cmp "$artifact" "$scratch/$name.drb"
done
echo "all artifacts round-trip"
```

The `dist/rules/*.rules` copies are the human-readable audit trail. CI also
checks that one exists for every artifact.

## 4. Check Content Change

`sha256` is the file hash. `content_sha256` is the rule payload hash from
`daer-drb inspect`. Rebuilding unchanged upstream data produces the same
`content_sha256`, so that field decides whether an update is real.

Compare a local build with the latest published manifest:

```bash
python3 tools/should_publish.py \
    --manifest dist/manifest.json \
    --url https://github.com/daeuniverse/drb-sets/releases/latest/download/manifest.json
```

It prints `true` or `false`. A missing previous release counts as a change. A
network failure is reported and also counts as a change: an outage must not
silently suppress a release.

For an offline comparison, pass a previous manifest on disk:

```bash
python3 tools/should_publish.py \
    --manifest dist/manifest.json \
    --previous /tmp/previous-manifest.json
```

## 5. Exercise the Pipeline Locally

The same structural checks CI runs can be run by hand:

```bash
# No Rust crate and no DRB framing knowledge in the pipeline.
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

`shellcheck` is optional locally; CI installs it and lints all shell entry points.
Run it for the installer too when changing its arguments or quoting.

## 6. Release Behavior

`.github/workflows/build-drb.yml` runs daily at 02:00 UTC and on changes to
`config/`, `rules/`, `scripts/`, `tools/`, or the workflow. It:

1. checks out `drb-sets` and the sibling `daer` repository;
2. builds `daer-drb` from `daer`;
3. runs the pipeline;
4. verifies every artifact with `inspect`;
5. compares `content_sha256` with the latest release;
6. creates a release only when the content changed.

Release assets are:

```text
*.drb
rules.tar.gz
sha256sums.txt
manifest.json
```

No `release` branch and no generated artifact is committed to Git. A daily
rebuild of unchanged data does not create a new release.

## 7. Before Merging a Change

- Run the full pipeline with the current sibling `daer`.
- Confirm `rule_plan.py` accepts the tag policy.
- Inspect `dist/rules/` for the intended edit and no unrelated churn.
- Confirm the artifact list still matches the tags in `config/`.
- Update the user-facing artifact tables when the published set changes.
- Do not commit `dist/` or `.cache/`.
