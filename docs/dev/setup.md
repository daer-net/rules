# Setup

How to prepare a checkout for pipeline development.

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| A sibling `daer` checkout | The compiler lives at `../daer/crates/daer-drb` |
| Rust toolchain and Cargo | Build `daer-drb` |
| Python 3.11 or later | `tomllib` is required by `rule_plan.py` |
| `curl` | Download upstream `.dat` files when the cache is empty |
| `sha256sum` | Verify release files |
| `shellcheck` | Optional locally; recommended when changing shell scripts |

The pipeline itself needs no root and no daemon. Root is only needed for a real
install into `/var/lib/daer`.

## Checkout Layout

The pipeline expects this shape:

```text
workspace/
├── daer/        # sibling checkout; sole compiler source
└── drb-sets/    # this repository
```

If the checkout is elsewhere, set `DAER_DIR` for the build and install scripts.

## Build the Compiler

```bash
cargo build --release --locked \
    --manifest-path ../daer/Cargo.toml --bin daer-drb
../daer/target/release/daer-drb --version
```

The version output must begin with `daer-drb`. The pipeline rejects a binary
that identifies itself as anything else, because that would be a second
implementation of the format.

## First Build

```bash
python3 tools/rule_plan.py
DAER_DRB=../daer/target/release/daer-drb ./scripts/build.sh
```

The first build downloads `geosite.dat` and `geoip.dat` into `.cache/`. Later
builds reuse them unless the files are removed.

## Local Checks

```bash
python3 -m py_compile \
    tools/dat_to_rules.py \
    tools/make_rules.py \
    tools/manifest.py \
    tools/merge_rules.py \
    tools/rule_plan.py \
    tools/should_publish.py

shellcheck install.sh scripts/build.sh

for artifact in dist/*.drb; do
    ../daer/target/release/daer-drb inspect "$artifact" >/dev/null
done
```

`shellcheck` is not required to run the pipeline; CI installs it and lints all
shell entry points. Run it for the installer as well when changing its quoting
or argument handling.

## Staging an Install

Do not test the installer against `/var/lib/daer` on a development host. Use a
staging directory and suppress privilege escalation:

```bash
./install.sh --core \
    --dest /tmp/daer-rules --no-sudo --dry-run
./install.sh --core \
    --dest /tmp/daer-rules --no-sudo
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `Python 3.11+ is required` | Use a newer interpreter; `tomllib` is part of the resolver |
| `daer-drb not found` | Build the sibling compiler or set `DAER_DRB` |
| `tomllib` import error under an old venv | Recreate the venv with Python 3.11+ |
| Download failure | Place `.dat` files under `.cache/` or pass `GEOSITE_DAT` / `GEOIP_DAT` |
| `shellcheck` not found | Install it from the distribution package manager; it is optional locally |
