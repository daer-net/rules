# Change Workflow

This document defines which surfaces must move together and what a review must
check before a pipeline change is merged.

## Change-to-Documentation Matrix

| Change | Required in the same change |
|--------|-----------------------------|
| Add or remove a published tag | `config/*-tags.txt`, the artifact tables in `README.md` and [Artifacts](../reference/artifacts.md), and `config/rules.toml` if the source mode changes |
| Change a source mode or path | `config/rules.toml`, [Pipeline Configuration](../reference/pipeline-config.md), and an overlay/authored file when required |
| Change CRS syntax or validation | `rules/README.md`, [Author Overlays](../how-to/author-rule-overlays.md), and the upstream `daer` ADR citation |
| Change `scripts/build.sh` behavior or outputs | [Build the Artifacts](../how-to/build-artifacts.md), [Scripts](../reference/scripts.md), and `docs/dev/build-and-run.md` |
| Change `install.sh` | [Install Artifacts into daer](../how-to/install-into-daer.md) and [Scripts](../reference/scripts.md) |
| Change the manifest or release gate | [Manifest and Checksums](../reference/manifest.md), [Verify a Build](../how-to/verify-and-release.md), and the workflow |
| Change the CI workflow | [Verify a Build](../how-to/verify-and-release.md), this page, and the workflow comment |
| Change the provider topology | [Rule-Set Topology](../explanation/rule-set-topology.md) and the artifact tables |
| Add a new local decision record | `docs/adr/` and its index; otherwise record the decision upstream in `daer` |

## Review Gates

### Mechanical

| Check | Command | Runs in CI |
|-------|---------|------------|
| No Rust crate | `test ! -e Cargo.toml && test ! -d src` | Yes |
| No DRB framing in scripts | `grep -rIn -e 'DAER_DRB$' -e 'DAER_MAGIC' -e 'DRB_HEADER' -e 'created_at' scripts/ tools/ install.sh` must not match | Yes |
| Plan resolves | `python3 tools/rule_plan.py` | Yes |
| Python compiles | `python3 -m py_compile tools/*.py` | Yes |
| Shell lint | `shellcheck install.sh scripts/build.sh` | Yes |
| Artifacts decode | `daer-drb inspect dist/*.drb` | Yes |
| Round trip | decompile and recompile every artifact; `cmp` must match | Yes |
| Audit trail exists | `test -s dist/rules/<name>.rules` for every artifact | Yes |
| Manifest matches disk | listed files, present files, and `artifact_count` agree | Yes |
| Overlay/authored modes compile | A temporary tag policy exercises both modes | Yes |
| Unknown tag refuses | The pipeline exits non-zero for an absent upstream tag | Yes |

`install.sh` and `scripts/build.sh` are the shell entry points; both are
linted in CI.

### Reasoning

- [ ] The change respects the no-encoder boundary.
- [ ] A new tag corresponds to a distinct routing action, not an upstream
      category that merely exists.
- [ ] IP and domain sets remain separate unless the change is explicitly an
      authored enterprise set.
- [ ] A removed tag is removed from the user-facing contract, not only from the
      build input.
- [ ] The artifact tables and the tag lists agree.
- [ ] No generated file under `dist/` or `.cache/` is staged.
- [ ] Public docs do not link into `docs/dev/`.

## Commit Hygiene

Use scoped, descriptive messages:

```text
feat(config): publish geosite-example
fix(install): reject a missing artifact before checksum verification
docs(reference): document content_sha256
chore(ci): round-trip every artifact
```

The body should name the affected artifact or tag, and the governing upstream
ADR when the change touches format, topology, or CRS syntax.

Do not commit:

- `dist/`;
- `.cache/`;
- `__pycache__/` or `*.pyc`;
- a `Cargo.toml`, `Cargo.lock`, or `src/`;
- a downloaded `.dat` file.

## Release Hygiene

1. Build with the current sibling `daer`.
2. Run `rule_plan.py`, the build, and the round-trip check.
3. Confirm `content_sha256` is unchanged for unrelated artifacts.
4. Update the artifact contract when the published set changes.
5. Let the release workflow create assets outside Git history.
6. Verify `sha256sums.txt` and `manifest.json` are attached to the release.
