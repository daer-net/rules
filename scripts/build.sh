#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# Three-stage DRB build pipeline (ADR-0001):
#   Stage 1 (fetch):     config/sources.toml  -> .cache/raw/* + sources.json
#   Stage 2 (normalize): .cache/raw/* + rules/ -> dist/rules/*.rules (CRS v3)
#   Stage 3 (pack):      dist/rules/*.rules   -> dist/*.drb + audit + manifest + guards
#
# Usage:
#   ./scripts/build.sh                      # run all three stages
#   ./scripts/build.sh --offline            # use cached .cache/raw/* without network I/O
#   ./scripts/build.sh --refresh            # force re-download of upstream sources
#   ./scripts/build.sh --stage fetch        # run Stage 1 only
#   ./scripts/build.sh --stage normalize    # run Stage 2 only (offline)
#   ./scripts/build.sh --stage pack         # run Stage 3 only (requires daer-drb)
#
# Environment:
#   DAER_DRB               Path to upstream daer-drb binary (auto-discovered if unset)
#   DAER_DIR               Path to sibling daer checkout (default: ../daer)
#   PREVIOUS_MANIFEST_URL  Optional URL to previous release manifest.json for volume-drop guard
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
TOOLS_DIR="${ROOT_DIR}/tools"
RAW_DIR="${ROOT_DIR}/.cache/raw"
DIST_DIR="${ROOT_DIR}/dist"
DIST_RULES_DIR="${DIST_DIR}/rules"
DAER_DIR="${DAER_DIR:-${ROOT_DIR}/../daer}"

STAGE="all"
OFFLINE=0
REFRESH=0

usage() {
    cat <<'EOF'
Usage: build.sh [OPTIONS]

Options:
  --stage STAGE   Stage to run: all (default), fetch, normalize, pack
  --offline       Do not download; require cached upstream files in .cache/raw/
  --refresh       Force re-download of all upstream files in Stage 1
  -h, --help      Show this help
EOF
}

while (($# > 0)); do
    case "$1" in
        --stage)
            [[ $# -ge 2 ]] || { echo "error: --stage needs a value" >&2; exit 1; }
            STAGE="$2"
            shift 2
            ;;
        --offline)
            OFFLINE=1
            shift
            ;;
        --refresh)
            REFRESH=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "error: unknown option '$1' (try --help)" >&2
            exit 1
            ;;
    esac
done

case "${STAGE}" in
    all|fetch|normalize|pack) ;;
    *)
        echo "error: unknown stage '${STAGE}' (expected: all, fetch, normalize, pack)" >&2
        exit 1
        ;;
esac

resolve_compiler() {
    local candidates=() candidate version
    if [[ -n "${DAER_DRB:-}" ]]; then
        candidates+=("${DAER_DRB}")
    fi
    candidates+=(
        "${DAER_DIR}/target/release/daer-drb"
        "${DAER_DIR}/target/debug/daer-drb"
    )
    if command -v daer-drb >/dev/null 2>&1; then
        candidates+=("$(command -v daer-drb)")
    fi

    for candidate in "${candidates[@]}"; do
        [[ -x "${candidate}" ]] || continue
        version="$("${candidate}" --version 2>/dev/null || true)"
        if [[ "${version}" != daer-drb\ * ]]; then
            echo "error: ${candidate} is not the upstream DRB producer." >&2
            echo "       expected 'daer-drb <version>', got '${version:-<no output>}'." >&2
            exit 1
        fi
        printf '%s\n' "${candidate}"
        return 0
    done

    cat >&2 <<EOF
error: daer-drb not found.

  Build it from the sibling daer checkout:
    cargo build --release --manifest-path ${DAER_DIR}/Cargo.toml -p daer-drb --bin daer-drb
  or pass DAER_DRB=/path/to/daer-drb.
EOF
    exit 1
}

run_fetch() {
    echo "=== Stage 1: Fetch Upstream Sources ==="
    local args=(--root "${ROOT_DIR}" --raw-dir "${RAW_DIR}")
    if ((OFFLINE)); then
        args+=(--offline)
    elif ((REFRESH)); then
        args+=(--refresh)
    fi
    python3 "${TOOLS_DIR}/fetch.py" "${args[@]}"
}

run_normalize() {
    echo ""
    echo "=== Stage 2: Normalize to CRS v3 ==="
    python3 "${TOOLS_DIR}/normalize.py" \
        --root "${ROOT_DIR}" \
        --raw-dir "${RAW_DIR}" \
        --out-dir "${DIST_RULES_DIR}"
}

run_pack() {
    echo ""
    echo "=== Stage 3: Compile, Verify & Pack ==="
    local drb_bin
    drb_bin="$(resolve_compiler)"
    echo "Using upstream compiler: ${drb_bin} ($("${drb_bin}" --version))"

    mkdir -p "${DIST_DIR}"
    rm -f "${DIST_DIR}"/*.drb "${DIST_DIR}"/sha256sums.txt "${DIST_DIR}"/manifest.json "${DIST_DIR}"/rules.tar.gz

    shopt -s nullglob
    local rule_files=("${DIST_RULES_DIR}"/*.rules)
    shopt -u nullglob
    if ((${#rule_files[@]} == 0)); then
        echo "error: no .rules files in ${DIST_RULES_DIR}; run Stage 2 (normalize) first." >&2
        exit 1
    fi

    local rule_file stem out_file summary name totals
    for rule_file in "${rule_files[@]}"; do
        stem="$(basename "${rule_file}" .rules)"
        out_file="${DIST_DIR}/${stem}.drb"
        "${drb_bin}" compile "${rule_file}" -o "${out_file}" >/dev/null

        summary="$("${drb_bin}" inspect "${out_file}")"
        name="$(awk '/^  name:/ { print $2 }' <<<"${summary}")"
        totals="$(awk '
            /^  v4 intervals:/ { v4 = $3 }
            /^  v6 intervals:/ { v6 = $3 }
            /^  domain patterns:/ { d = $3 }
            END { print (v4 + 0) + (v6 + 0) + (d + 0) }' <<<"${summary}")"

        if [[ "${name}" != "${stem}" ]]; then
            echo "error: ${out_file} compiled as '${name}', expected '${stem}'." >&2
            exit 1
        fi
        if [[ "${totals}" -eq 0 ]]; then
            echo "error: ${out_file} compiled to 0 rules." >&2
            exit 1
        fi
        printf 'Compiled %-24s -> %s (%s entries)\n' "${stem}" "$(basename "${out_file}")" "${totals}"
    done

    echo ""
    echo "=== Packing Audit Trail & Checksums ==="
    tar --sort=name --mtime='UTC 2020-01-01' --owner=0 --group=0 --numeric-owner \
        -cf - -C "${DIST_RULES_DIR}" . | gzip -n >"${DIST_DIR}/rules.tar.gz"

    (
        cd "${DIST_DIR}"
        shopt -s nullglob
        artifacts=(*.drb rules.tar.gz)
        sha256sum "${artifacts[@]}" >sha256sums.txt
    )

    local manifest_args=(--dist "${DIST_DIR}" --compiler "${drb_bin}")
    if [[ -f "${RAW_DIR}/sources.json" ]]; then
        manifest_args+=(--sources-json "${RAW_DIR}/sources.json")
    fi
    python3 "${TOOLS_DIR}/manifest.py" "${manifest_args[@]}"

    echo ""
    echo "=== Running Drift & Canary Guards ==="
    local guard_args=(--root "${ROOT_DIR}" --dist "${DIST_DIR}" --compiler "${drb_bin}")
    if [[ -n "${PREVIOUS_MANIFEST_URL:-}" ]]; then
        guard_args+=(--previous-url "${PREVIOUS_MANIFEST_URL}")
    fi
    python3 "${TOOLS_DIR}/guard.py" "${guard_args[@]}"

    echo ""
    echo "=== Build Complete ==="
    ls -lh "${DIST_DIR}"
}

case "${STAGE}" in
    all)
        run_fetch
        run_normalize
        run_pack
        ;;
    fetch)
        run_fetch
        ;;
    normalize)
        run_normalize
        ;;
    pack)
        run_pack
        ;;
esac
