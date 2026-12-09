#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# Installs compiled DRB artifacts into daer's operator-managed rule directory
# (/var/lib/daer/rules), either from a local dist/ build or directly from a
# GitHub Release (--release).
#
# Usage:
#   ./install.sh                              # install all local dist/*.drb
#   ./install.sh --core                       # install recommended core sets
#   ./install.sh --release --core             # fetch latest GitHub Release + install core
#   ./install.sh --release --core --reload    # fetch, install, daer check, reload daer
#   ./install.sh --release v1 --repo daer-net/rules geo-cn-ip geo-cn-site
#
# Environment:
#   DAER_RULES_DIR  destination (default: /var/lib/daer/rules)
#   DAER_CONFIG     config path for --reload check (default: /etc/daer/config.toml)
#   DAER_DRB        path to daer-drb binary (else auto-discovered)
#   DAER_DIR        root of sibling daer checkout (default: ../daer)
#   DIST_DIR        local artifact directory (default: <repo>/dist)
#   DRB_REPO        GitHub repo for --release (default: daer-net/rules)
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${SCRIPT_DIR}"
DIST_DIR="${DIST_DIR:-${ROOT_DIR}/dist}"
DEST="${DAER_RULES_DIR:-/var/lib/daer/rules}"
DAER_CONFIG="${DAER_CONFIG:-/etc/daer/config.toml}"
DAER_DIR="${DAER_DIR:-${ROOT_DIR}/../daer}"
REPO="${DRB_REPO:-daer-net/rules}"

USE_SUDO=1
DRY_RUN=0
VERIFY=1
CORE=0
RELOAD=0
FROM_RELEASE=0
RELEASE_TAG="latest"
REQUESTED=()
SELECTED=()
TMP_DIST=""

cleanup() {
    if [[ -n "${TMP_DIST}" && -d "${TMP_DIST}" ]]; then
        rm -rf "${TMP_DIST}"
    fi
}
trap cleanup EXIT

# The recommended production set: adblock (+ allowlist), private IPs, China IPs,
# China sites, and non-China sites.
CORE_ARTIFACTS=(
    "adblock-allow.drb"
    "adblock.drb"
    "geo-private-ip.drb"
    "geo-cn-ip.drb"
    "geo-cn-site.drb"
    "geo-noncn-site.drb"
)

usage() {
    cat <<'EOF'
Install compiled DRB artifacts into daer's operator-managed rule directory.

Usage:
  install.sh [OPTIONS] [ARTIFACT...]

Arguments:
  ARTIFACT...            Artifact names to install ("geo-cn-ip", "geo-cn-ip.drb",
                         or "dist/geo-cn-ip.drb"). Default: all available .drb files.

Options:
  -n, --dry-run          Print commands and configuration hints without writing.
  -d, --dest DIR         Destination directory (default: /var/lib/daer/rules).
  -c, --compiler PATH    daer-drb binary used to decode-check artifacts.
      --core             Install the recommended core set (adblock + geo).
      --release [TAG]    Download artifacts from GitHub Release (default: latest)
                         instead of reading local dist/.
      --repo OWNER/REPO  GitHub repository for --release (default: daer-net/rules).
      --reload           Run `daer check` and `systemctl reload daer` after install.
      --no-sudo          Fail instead of invoking sudo when destination is not writable.
      --no-verify        Skip `daer-drb inspect` decode check (checksums still verified).
  -h, --help             Show this help.
EOF
}

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

while (($# > 0)); do
    case "$1" in
        -n|--dry-run)
            DRY_RUN=1
            shift
            ;;
        -d|--dest)
            [[ $# -ge 2 ]] || die "--dest needs a directory"
            DEST="$2"
            shift 2
            ;;
        -c|--compiler)
            [[ $# -ge 2 ]] || die "--compiler needs a path"
            COMPILER="$2"
            shift 2
            ;;
        --core)
            CORE=1
            shift
            ;;
        --release)
            FROM_RELEASE=1
            shift
            if (($# > 0)) && [[ "$1" != -* && "$1" != *.drb ]]; then
                # Treat optional argument as tag if it looks like a release tag or 'latest'.
                if [[ "$1" == "latest" || "$1" == release-* || "$1" == v* ]]; then
                    RELEASE_TAG="$1"
                    shift
                fi
            fi
            ;;
        --repo)
            [[ $# -ge 2 ]] || die "--repo needs OWNER/REPO"
            REPO="$2"
            shift 2
            ;;
        --reload)
            RELOAD=1
            shift
            ;;
        --no-sudo)
            USE_SUDO=0
            shift
            ;;
        --no-verify)
            VERIFY=0
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while (($# > 0)); do
                REQUESTED+=("$1")
                shift
            done
            ;;
        -*)
            die "unknown option '$1' (try --help)"
            ;;
        *)
            REQUESTED+=("$1")
            shift
            ;;
    esac
done

normalize_artifact() {
    local value="$1" base
    base="${value##*/}"
    [[ -n "${base}" ]] || return 1
    [[ "${base}" == *.drb ]] || base="${base}.drb"
    printf '%s\n' "${base}"
}

if ((CORE)); then
    REQUESTED=("${CORE_ARTIFACTS[@]}" "${REQUESTED[@]}")
fi

if ((FROM_RELEASE)); then
    command -v curl >/dev/null 2>&1 || die "curl is required for --release"
    TMP_DIST="$(mktemp -d)"
    DIST_DIR="${TMP_DIST}"
    if [[ "${RELEASE_TAG}" == "latest" ]]; then
        BASE_URL="https://github.com/${REPO}/releases/latest/download"
    else
        BASE_URL="https://github.com/${REPO}/releases/download/${RELEASE_TAG}"
    fi

    echo "Fetching release checksums from ${BASE_URL}/sha256sums.txt..."
    curl -fsSL -o "${DIST_DIR}/sha256sums.txt" "${BASE_URL}/sha256sums.txt" \
        || die "failed to download ${BASE_URL}/sha256sums.txt"

    if ((${#REQUESTED[@]} == 0)); then
        while read -r _hash filename; do
            filename="${filename#\*}"
            [[ "${filename}" == *.drb ]] && REQUESTED+=("${filename}")
        done <"${DIST_DIR}/sha256sums.txt"
    fi
    ((${#REQUESTED[@]} > 0)) || die "no .drb artifacts listed in release sha256sums.txt"

    declare -A seen_dl=()
    for item in "${REQUESTED[@]}"; do
        base="$(normalize_artifact "${item}")" || die "invalid artifact name: ${item}"
        if [[ -z "${seen_dl[${base}]:-}" ]]; then
            seen_dl["${base}"]=1
            echo "Downloading ${base}..."
            curl -fsSL -o "${DIST_DIR}/${base}" "${BASE_URL}/${base}" \
                || die "failed to download ${BASE_URL}/${base}"
        fi
    done
else
    [[ -d "${DIST_DIR}" ]] || die "artifact directory not found: ${DIST_DIR}
       run ./scripts/build.sh first, pass --release, or set DIST_DIR."

    shopt -s nullglob
    all_artifacts=("${DIST_DIR}"/*.drb)
    shopt -u nullglob
    ((${#all_artifacts[@]} > 0)) || die "no .drb artifacts in ${DIST_DIR}
       run ./scripts/build.sh first, or pass --release."

    if ((${#REQUESTED[@]} == 0)); then
        REQUESTED=("${all_artifacts[@]}")
    fi
fi

declare -A seen=()
for item in "${REQUESTED[@]}"; do
    base="$(normalize_artifact "${item}")" || die "invalid artifact name: ${item}"
    [[ -f "${DIST_DIR}/${base}" ]] || die "artifact not found: ${DIST_DIR}/${base}"
    if [[ -z "${seen[${base}]:-}" ]]; then
        seen["${base}"]=1
        SELECTED+=("${base}")
    fi
done
((${#SELECTED[@]} > 0)) || die "no artifacts selected."

if [[ -f "${DIST_DIR}/sha256sums.txt" ]]; then
    echo "Verifying release checksums..."
    (cd "${DIST_DIR}" && sha256sum -c --ignore-missing sha256sums.txt)
else
    echo "warning: ${DIST_DIR}/sha256sums.txt is absent; skipping file checksums." >&2
fi

resolve_compiler() {
    local candidates=() candidate version
    if [[ -n "${COMPILER:-}" ]]; then
        candidates+=("${COMPILER}")
    elif [[ -n "${DAER_DRB:-}" ]]; then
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
            printf 'error: %s is not the upstream DRB reader.\n' "${candidate}" >&2
            exit 1
        fi
        printf '%s\n' "${candidate}"
        return 0
    done

    cat >&2 <<EOF
error: daer-drb not found.

  Install daer (which provides /usr/bin/daer-drb), build from ${DAER_DIR},
  pass -c /path/to/daer-drb, or use --no-verify if sha256sums.txt is sufficient.
EOF
    exit 1
}

if ((VERIFY)); then
    DRB_BIN="$(resolve_compiler)"
    echo "Validating artifacts with ${DRB_BIN}..."
    for artifact in "${SELECTED[@]}"; do
        if ! "${DRB_BIN}" inspect "${DIST_DIR}/${artifact}" >/dev/null; then
            die "${artifact} does not decode with ${DRB_BIN}"
        fi
    done
else
    echo "warning: --no-verify given; artifacts were not decoded with daer-drb." >&2
fi

needs_privilege=0
if [[ "$(id -u)" -ne 0 ]]; then
    if [[ -d "${DEST}" ]]; then
        [[ -w "${DEST}" ]] || needs_privilege=1
    else
        probe="${DEST}"
        while [[ ! -e "${probe}" ]]; do
            parent="$(dirname -- "${probe}")"
            [[ "${parent}" != "${probe}" ]] || break
            probe="${parent}"
        done
        [[ -w "${probe}" ]] || needs_privilege=1
    fi
fi

prefix=()
if ((needs_privilege)); then
    if ((USE_SUDO)); then
        prefix=(sudo)
    else
        die "${DEST} is not writable and --no-sudo was given."
    fi
fi

run() {
    if ((DRY_RUN)); then
        printf '  would run:'
        printf ' %q' "$@"
        printf '\n'
    else
        "$@"
    fi
}

echo
echo "Installing ${#SELECTED[@]} artifact(s) into ${DEST}..."
run "${prefix[@]}" install -d -m 0755 "${DEST}"

install_paths=()
for artifact in "${SELECTED[@]}"; do
    install_paths+=("${DIST_DIR}/${artifact}")
done
run "${prefix[@]}" install -m 0644 "${install_paths[@]}" "${DEST}"

if ((DRY_RUN)); then
    echo "Dry run complete; no files were written."
else
    echo "Installed ${#SELECTED[@]} artifact(s)."
fi

if ((RELOAD)); then
    echo
    echo "Validating configuration and reloading daer..."
    reload_prefix=()
    if [[ "$(id -u)" -ne 0 ]]; then
        if ((USE_SUDO)); then
            reload_prefix=(sudo)
        else
            die "--reload requires root privileges and --no-sudo was given."
        fi
    fi
    run "${reload_prefix[@]}" daer check -c "${DAER_CONFIG}"
    run "${reload_prefix[@]}" systemctl reload daer
fi

is_selected() {
    local target="$1" item
    for item in "${SELECTED[@]}"; do
        [[ "${item}" == "${target}" ]] && return 0
    done
    return 1
}

provider_name() {
    local tag="${1%.drb}"
    tag="${tag//\!/not-}"
    printf '%s\n' "${tag}"
}

echo
echo "=== daer configuration hints ==="
cat <<EOF
daer does not scan ${DEST}. Declare only the sets you route with in
${DAER_CONFIG}. File providers have no background refresh: rerun this script
with --reload after updating artifacts.

Merge the [[rule-set]] tables below into the existing configuration. Do not add
a second schema = 6 line or a second [routing] table.
EOF

for artifact in "${SELECTED[@]}"; do
    tag="$(provider_name "${artifact}")"
    cat <<EOF

[[rule-set]]
name = "${tag}"
type = "file"
path = "${DEST}/${artifact}"
format = "drb"
EOF
done

echo
echo "# Recommended evaluation order for the installed sets (schema = 6)."
echo "[routing]"
echo 'default = "proxy"    # replace with your election name if it differs'
if is_selected "adblock-allow.drb"; then
    cat <<'EOF'

# AdBlock allowlist must come before `adblock` to override upstream `@@` exceptions.
[[routing.rule]]
match = "rule-set(adblock-allow)"
action = "direct"    # or your preferred outbound for allowlisted domains
EOF
fi
if is_selected "adblock.drb"; then
    cat <<'EOF'

[[routing.rule]]
match = "rule-set(adblock)"
action = "block"
EOF
fi
if is_selected "geo-private-ip.drb"; then
    cat <<'EOF'

[[routing.rule]]
match = "rule-set(geo-private-ip)"
action = "direct"
EOF
fi
if is_selected "geo-cn-ip.drb"; then
    cat <<'EOF'

[[routing.rule]]
match = "rule-set(geo-cn-ip)"
action = "direct"
EOF
fi
if is_selected "geo-cn-site.drb"; then
    cat <<'EOF'

[[routing.rule]]
match = "rule-set(geo-cn-site)"
action = "direct"
EOF
fi
if is_selected "geo-noncn-site.drb"; then
    cat <<'EOF'

[[routing.rule]]
match = "rule-set(geo-noncn-site)"
action = "proxy"
EOF
fi

cat <<EOF

Validate before reloading:
  sudo daer check -c ${DAER_CONFIG}
  daer route -c ${DAER_CONFIG} 1.1.1.1 --domain www.baidu.com --why

Apply without dropping live flows:
  sudo systemctl reload daer
EOF
