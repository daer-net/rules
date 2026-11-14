#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# Installs compiled DRB artifacts into daer's operator-managed rule directory.
#
# daer does not scan this directory. Only a file named by a [[rule-set]] entry is
# loaded, so installing an unused artifact is harmless. This script verifies the
# release checksums and asks the upstream daer-drb reader to decode each selected
# artifact before copying it, then prints the configuration entries to declare.
#
# Usage:
#   ./install.sh                    # install every dist/*.drb
#   ./install.sh --core             # install the recommended core set
#   ./install.sh geosite-cn geoip-cn
#   ./install.sh --dest /tmp/rules --no-sudo --dry-run
#
# Environment:
#   DAER_RULES_DIR  destination (default: /var/lib/daer/rules)
#   DAER_DRB        path to the upstream compiler (else auto-discovered)
#   DAER_DIR        root of the sibling daer checkout (default: ../daer)
#   DIST_DIR        artifact directory (default: <repo>/dist)
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${SCRIPT_DIR}"
DIST_DIR="${DIST_DIR:-${ROOT_DIR}/dist}"
DEST="${DAER_RULES_DIR:-/var/lib/daer/rules}"
DAER_DIR="${DAER_DIR:-${ROOT_DIR}/../daer}"

USE_SUDO=1
DRY_RUN=0
VERIFY=1
CORE=0
REQUESTED=()
SELECTED=()

# The recommended production set from daer's operator guide. These are the sets
# that express distinct routing actions rather than one provider per website.
CORE_ARTIFACTS=(
    "geosite-category-ads-all.drb"
    "geoip-private.drb"
    "geoip-cn.drb"
    "geosite-cn.drb"
    "geosite-geolocation-!cn.drb"
)

usage() {
    cat <<'EOF'
Install compiled DRB artifacts into daer's operator-managed rule directory.

Usage:
  install.sh [OPTIONS] [ARTIFACT...]

Arguments:
  ARTIFACT...            Artifact names or tags to install. "geosite-cn",
                         "geosite-cn.drb" and "dist/geosite-cn.drb" are
                         equivalent. Default: every dist/*.drb artifact.

Options:
  -n, --dry-run          Print the install commands and configuration hints
                         without writing anything.
  -d, --dest DIR         Destination directory (default: /var/lib/daer/rules,
                         or DAER_RULES_DIR).
  -c, --compiler PATH    daer-drb binary used to validate the artifacts. The
                         default is DAER_DRB, then ../daer/target/{release,debug},
                         then daer-drb on PATH.
      --core             Install the recommended core set (ads, private IPs,
                         China IPs, China sites, non-China sites).
      --no-sudo          Fail instead of using sudo when the destination is not
                         writable. Useful in packaging or automation.
      --no-verify        Skip the daer-drb decode check. Not recommended: an
                         artifact the daemon cannot read must not be installed.
  -h, --help             Show this help.

After a successful install, the script prints:
  * one [[rule-set]] table per installed artifact, using absolute file paths;
  * a recommended [routing] block for the sets that are installed;
  * the check, route, and reload commands to validate the change.

The printed TOML is a merge hint, not a replacement for /etc/daer/config.toml.
Do not add a second schema or [routing] table to an existing configuration.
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

[[ -d "${DIST_DIR}" ]] || die "artifact directory not found: ${DIST_DIR}
       run ./scripts/build.sh first, or set DIST_DIR to an existing build."

shopt -s nullglob
all_artifacts=("${DIST_DIR}"/*.drb)
shopt -u nullglob
((${#all_artifacts[@]} > 0)) || die "no .drb artifacts in ${DIST_DIR}
       run ./scripts/build.sh first."

if ((CORE)); then
    REQUESTED=("${CORE_ARTIFACTS[@]}" "${REQUESTED[@]}")
fi
if ((${#REQUESTED[@]} == 0)); then
    REQUESTED=("${all_artifacts[@]}")
fi

# Accept a tag, a filename, or a path; reject anything that is not a .drb.
normalize_artifact() {
    local value="$1" base
    base="${value##*/}"
    [[ -n "${base}" ]] || return 1
    [[ "${base}" == *.drb ]] || base="${base}.drb"
    printf '%s\n' "${base}"
}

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

# File checksums cover the release as a whole. --ignore-missing lets a caller
# install a subset from a partial copy while still detecting corruption in every
# file that is present.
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
            printf '       expected "daer-drb <version>", got "%s".\n' \
                "${version:-<no output>}" >&2
            exit 1
        fi
        printf '%s\n' "${candidate}"
        return 0
    done

    cat >&2 <<EOF
error: daer-drb not found.

  The only DRB reader is ${DAER_DIR}/crates/daer-drb. Either build it:
    cargo build --release --manifest-path ${DAER_DIR}/Cargo.toml --bin daer-drb
  or point this script at an installed copy:
    DAER_DRB=\$(command -v daer-drb) $0

  Use --no-verify only when you accept that the installed artifacts were not
  decoded by the daemon's reader.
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
    echo "warning: --no-verify given; artifacts were not decoded." >&2
fi

# Resolve write access before creating anything. The default destination needs
# sudo on a normal host; an explicitly writable --dest does not.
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
        die "${DEST} is not writable and --no-sudo was given.
       rerun as root, choose a writable --dest, or omit --no-sudo."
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

is_selected() {
    local target="$1" item
    for item in "${SELECTED[@]}"; do
        [[ "${item}" == "${target}" ]] && return 0
    done
    return 1
}

# Provider names are rule-expression identifiers, not filenames. daer's grammar
# accepts [A-Za-z0-9_./+-] for a name, so a tag containing "!" cannot be used
# verbatim. Keep the printed configuration parseable.
provider_name() {
    local tag="${1%.drb}"
    tag="${tag//\!/not-}"
    printf '%s\n' "${tag}"
}

echo
echo "=== daer configuration hints ==="
cat <<EOF
daer does not scan ${DEST}. Declare only the sets you route with in
/etc/daer/config.toml. File providers have no background refresh: rerun this
script and reload the daemon after replacing an artifact.

Merge the [[rule-set]] tables below into the existing configuration. Do not add
a second schema = 2 line or a second [routing] table.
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
echo "# Recommended evaluation order for the installed sets."
echo "# Merge these lines into the existing [routing] rules list."
echo "[routing]"
echo "rules = ["
if is_selected "geosite-category-ads-all.drb"; then
    echo '    "rule-set(geosite-category-ads-all) -> block",'
fi
if is_selected "geoip-private.drb"; then
    echo '    "rule-set(geoip-private) -> direct",'
fi
if is_selected "geoip-cn.drb"; then
    echo '    "rule-set(geoip-cn) -> direct",'
fi
if is_selected "geosite-cn.drb"; then
    echo '    "rule-set(geosite-cn) -> direct",'
fi
if is_selected "geosite-geolocation-!cn.drb"; then
    printf '    "rule-set(%s) -> proxy",\n' \
        "$(provider_name "geosite-geolocation-!cn.drb")"
fi
echo "]"
echo 'fallback = "proxy"    # replace with your election name if it differs'

cat <<EOF

Sets without a line above are declared but not recommended automatically:
add "rule-set(<name>) -> <direct|block|election>" only where you need it.

Validate before reloading:
  sudo daer check -c /etc/daer/config.toml
  sudo daer check --host -c /etc/daer/config.toml
  daer route www.baidu.com --why -c /etc/daer/config.toml

Apply without dropping live flows:
  sudo systemctl reload daer
EOF
