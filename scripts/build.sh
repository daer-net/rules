#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# Builds DRB rule artifacts from the tracked authoring layer and upstream geodata.
#
# Source policy:
#   config/geosite-tags.txt, config/geoip-tags.txt  which artifacts exist
#   config/rules.toml                               per-tag source mode
#   rules/                                          tracked overlay/authored rules
#   upstream .dat                                   downloaded into .cache/ only
#
# Modes (see rules/README.md):
#   upstream  generate the complete rule set from the upstream .dat
#   overlay   generate from upstream, then append a tracked overlay
#   authored  compile a tracked .rules file directly; no upstream lookup
#
# Output:
#   dist/*.drb             release artifacts
#   dist/rules/*.rules     the exact rules each artifact was compiled from
#   dist/rules.tar.gz      deterministic audit archive for the release
#   dist/sha256sums.txt
#   dist/manifest.json
#
# Usage:
#   DAER_DRB=/path/to/daer-drb ./scripts/build.sh
#   ./scripts/build.sh                       # auto-discovers ../daer/target/{release,debug}
#
# Environment:
#   DAER_DRB       Path to the upstream compiler. Required unless discoverable.
#   DAER_DIR       Root of the sibling `daer` checkout (default: ../daer).
#   GEOSITE_DAT    Use an existing geosite.dat instead of downloading one.
#   GEOIP_DAT      Use an existing geoip.dat instead of downloading one.
#   ALLOW_MISSING  Comma-separated tags permitted to be absent upstream (default: none).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
DIST_RULES_DIR="${DIST_DIR}/rules"
WORKDIR="${ROOT_DIR}/.cache"
WORK_RULES_DIR="${WORKDIR}/rules"
DAER_DIR="${DAER_DIR:-${ROOT_DIR}/../daer}"
TOOLS_DIR="${ROOT_DIR}/tools"

UPSTREAM_URL_GEOSITE="https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat"
UPSTREAM_URL_GEOIP="https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geoip.dat"

# Accepts only the upstream producer. A binary that answers with another name is a
# second implementation of the format, which is the one thing this pipeline forbids.
resolve_compiler() {
    local candidates=() candidate version
    if [[ -n "${DAER_DRB:-}" ]]; then
        candidates+=("${DAER_DRB}")
    fi
    candidates+=(
        "${DAER_DIR}/target/release/daer-drb"
        "${DAER_DIR}/target/debug/daer-drb"
    )
    if command -v daer-drb &>/dev/null; then
        candidates+=("$(command -v daer-drb)")
    fi

    for candidate in "${candidates[@]}"; do
        [[ -x "${candidate}" ]] || continue
        version="$("${candidate}" --version 2>/dev/null || true)"
        if [[ "${version}" != daer-drb\ * ]]; then
            echo "error: ${candidate} is not the upstream DRB producer." >&2
            echo "       expected 'daer-drb <version>', got '${version:-<no output>}'." >&2
            echo "       this repository publishes what ../daer produces; it does not ship its own compiler." >&2
            exit 1
        fi
        echo "${candidate}"
        return 0
    done

    cat >&2 <<EOF
error: daer-drb not found.

  The DRB compiler is ${DAER_DIR}/crates/daer-drb. Either
    cargo build --release --manifest-path ${DAER_DIR}/Cargo.toml --bin daer-drb
  or point at an installed copy:
    DAER_DRB=\$(command -v daer-drb) $0

  Building a compiler inside this repository is not supported: it would be a second
  implementation of the format, and the artifacts could drift from what daer reads.
EOF
    exit 1
}

DRB_BIN="$(resolve_compiler)"
echo "Using upstream compiler: ${DRB_BIN}"
"${DRB_BIN}" --version

# Every declared tag must exist upstream unless it is authored or named in
# ALLOW_MISSING. A silently skipped tag is a published artifact that disappears
# from the release without anyone noticing.
is_allowed_missing() {
    local tag="$1" entry entries=()
    IFS=',' read -ra entries <<<"${ALLOW_MISSING:-}"
    for entry in "${entries[@]}"; do
        [[ "${entry// /}" == "${tag}" ]] && return 0
    done
    return 1
}

# generate_rules <kind> <source.dat> <tag> <output>
# Returns 0 on success, 2 when the tag is absent but allowed to be missing.
generate_rules() {
    local kind="$1" source="$2" tag="$3" output="$4"
    local error_log="${output}.err"

    rm -f "${output}" "${error_log}"
    if python3 "${TOOLS_DIR}/dat_to_rules.py" --kind "${kind}" --dat "${source}" \
        --code "${tag}" --output "${output}" >/dev/null 2>"${error_log}"; then
        rm -f "${error_log}"
        return 0
    else
        local status=$?
        if grep -q "not found in" "${error_log}" 2>/dev/null && is_allowed_missing "${tag}"; then
            echo "note: ${kind}:${tag} is absent upstream and is listed in ALLOW_MISSING." >&2
            rm -f "${output}" "${error_log}"
            return 2
        fi
        echo "error: ${kind}:${tag} could not be unpacked from ${source} (exit ${status})." >&2
        sed 's/^/       /' "${error_log}" >&2 || true
        rm -f "${output}" "${error_log}"
        return 1
    fi
}

# convert_one <kind> <tag> <mode> <source>
#
# `source` is the tracked overlay/authored file for those modes, and empty for
# upstream.
convert_one() {
    local kind="$1" tag="$2" mode="$3" source="$4"
    local out_file="${DIST_DIR}/${kind}-${tag}.drb"
    local generated="${WORK_RULES_DIR}/${kind}-${tag}.rules"
    local final_rules="${WORK_RULES_DIR}/${kind}-${tag}.final.rules"
    local published_rules="${DIST_RULES_DIR}/${kind}-${tag}.rules"
    local source_dat=""

    case "${kind}" in
        geosite) source_dat="${GEOSITE_DAT}" ;;
        geoip) source_dat="${GEOIP_DAT}" ;;
        *)
            echo "error: unknown rule kind '${kind}' for tag '${tag}'." >&2
            return 1
            ;;
    esac

    echo "Building ${kind}:${tag} (${mode})..."
    rm -f "${generated}" "${final_rules}" "${out_file}" "${published_rules}"

    case "${mode}" in
        upstream)
            if generate_rules "${kind}" "${source_dat}" "${tag}" "${generated}"; then
                :
            else
                local status=$?
                [[ "${status}" -eq 2 ]] && return 0
                return 1
            fi
            cp "${generated}" "${final_rules}"
            ;;
        overlay)
            if generate_rules "${kind}" "${source_dat}" "${tag}" "${generated}"; then
                :
            else
                local status=$?
                [[ "${status}" -eq 2 ]] && return 0
                return 1
            fi
            if ! python3 "${TOOLS_DIR}/merge_rules.py" \
                --base "${generated}" --overlay "${source}" --output "${final_rules}"; then
                rm -f "${out_file}" "${published_rules}" "${final_rules}"
                echo "error: ${kind}:${tag} overlay could not be merged: ${source}" >&2
                return 1
            fi
            ;;
        authored)
            if [[ ! -f "${source}" ]]; then
                echo "error: ${kind}:${tag} authored rules not found: ${source}" >&2
                return 1
            fi
            cp "${source}" "${final_rules}"
            ;;
        *)
            echo "error: unknown mode '${mode}' for ${kind}:${tag}." >&2
            return 1
            ;;
    esac

    local -a compile_args=(compile "${final_rules}" -o "${out_file}")

    if ! "${DRB_BIN}" "${compile_args[@]}" >/dev/null; then
        rm -f "${out_file}" "${published_rules}" "${final_rules}"
        echo "error: ${kind}:${tag} did not compile from ${final_rules}." >&2
        return 1
    fi

    # An artifact that decodes to nothing is almost always an upstream rename that
    # kept a same-named stub behind, and it routes no traffic. Treat it as a failure.
    # A single rule is valid (small authored sets exist), so only zero is empty.
    local totals
    totals="$("${DRB_BIN}" inspect "${out_file}" | awk '
        /^  v4 intervals:/ { v4 = $3 }
        /^  v6 intervals:/ { v6 = $3 }
        /^  domain patterns:/ { d = $3 }
        END { print (v4 + 0) + (v6 + 0) + (d + 0) }')"
    if [[ "${totals}" -eq 0 ]]; then
        echo "error: ${kind}:${tag} compiled to an empty rule set (${out_file})." >&2
        rm -f "${out_file}" "${published_rules}" "${final_rules}"
        return 1
    fi

    cp "${final_rules}" "${published_rules}"
    return 0
}

mkdir -p "${DIST_DIR}" "${DIST_RULES_DIR}" "${WORKDIR}" "${WORK_RULES_DIR}"
# The tracked `rules/` directory is never cleaned. Only generated and published
# outputs from a previous run are removed.
rm -f "${DIST_DIR}"/*.drb "${DIST_DIR}"/sha256sums.txt "${DIST_DIR}"/manifest.json "${DIST_DIR}"/rules.tar.gz
rm -f "${DIST_RULES_DIR}"/*.rules
rm -f "${WORK_RULES_DIR}"/*.rules "${WORK_RULES_DIR}"/*.err

plan_file="$(mktemp)"
trap 'rm -f "${plan_file}"' EXIT
python3 "${TOOLS_DIR}/rule_plan.py" --root "${ROOT_DIR}" >"${plan_file}"
if [[ ! -s "${plan_file}" ]]; then
    echo "error: the build plan is empty; check config/*-tags.txt." >&2
    exit 1
fi

needs_geosite=0
needs_geoip=0
tag_count=0
while IFS=$'\t' read -r kind _ mode _; do
    tag_count=$((tag_count + 1))
    if [[ "${mode}" != "authored" ]]; then
        case "${kind}" in
            geosite) needs_geosite=1 ;;
            geoip) needs_geoip=1 ;;
        esac
    fi
done <"${plan_file}"

GEOSITE_DAT="${GEOSITE_DAT:-${WORKDIR}/geosite.dat}"
GEOIP_DAT="${GEOIP_DAT:-${WORKDIR}/geoip.dat}"

download_if_missing() {
    local path="$1" url="$2" label="$3"
    if [[ -f "${path}" ]]; then
        return 0
    fi
    echo "Downloading ${label} from ${url}..."
    mkdir -p "$(dirname "${path}")"
    curl -fsSL -o "${path}" "${url}"
}

if [[ "${needs_geosite}" == 1 ]]; then
    download_if_missing "${GEOSITE_DAT}" "${UPSTREAM_URL_GEOSITE}" "geosite.dat"
    echo "Source geosite.dat: $(du -h "${GEOSITE_DAT}" | cut -f1)"
fi
if [[ "${needs_geoip}" == 1 ]]; then
    download_if_missing "${GEOIP_DAT}" "${UPSTREAM_URL_GEOIP}" "geoip.dat"
    echo "Source geoip.dat:   $(du -h "${GEOIP_DAT}" | cut -f1)"
fi

echo ""
echo "=== Building ${tag_count} artifact(s) ==="
failures=0
while IFS=$'\t' read -r kind tag mode source; do
    convert_one "${kind}" "${tag}" "${mode}" "${source}" \
        || failures=$((failures + 1))
done <"${plan_file}"

if [[ "${failures}" -ne 0 ]]; then
    echo "" >&2
    echo "error: ${failures} declared tag(s) did not produce an artifact." >&2
    exit 1
fi

echo ""
echo "=== Packing the audit trail ==="
tar --sort=name --mtime='UTC 2020-01-01' --owner=0 --group=0 --numeric-owner \
    -cf - -C "${DIST_RULES_DIR}" . | gzip -n >"${DIST_DIR}/rules.tar.gz"
echo "Wrote ${DIST_DIR}/rules.tar.gz"

echo ""
echo "=== Generating Checksums ==="
(
    cd "${DIST_DIR}"
    shopt -s nullglob
    artifacts=(*.drb rules.tar.gz)
    if [[ "${#artifacts[@]}" -eq 0 ]]; then
        echo "error: no artifacts to checksum." >&2
        exit 1
    fi
    sha256sum "${artifacts[@]}" >sha256sums.txt
)
echo "Generated sha256sums.txt for $(find "${DIST_DIR}" -maxdepth 1 -type f -name '*.drb' | wc -l) DRB artifacts."

echo ""
echo "=== Generating manifest.json ==="
manifest_args=(--dist "${DIST_DIR}" --compiler "${DRB_BIN}")
if [[ "${needs_geosite}" == 1 ]]; then
    manifest_args+=(--source "geosite.dat=${GEOSITE_DAT}")
fi
if [[ "${needs_geoip}" == 1 ]]; then
    manifest_args+=(--source "geoip.dat=${GEOIP_DAT}")
fi
python3 "${TOOLS_DIR}/manifest.py" "${manifest_args[@]}"

echo ""
echo "=== Build Complete ==="
ls -lh "${DIST_DIR}"
