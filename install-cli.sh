#!/bin/sh
# Downloads, OpenSSH-signature- and SHA-256-verifies, and installs the matching
# DRIFT Free release package for Linux (x86_64) or macOS (arm64 / x86_64) when
# the skill was installed standalone (e.g. via `npx skills add rad-ox/drift`).
set -eu

DEFAULT_VERSION="0.15.0"
REPO="${DRIFT_GITHUB_REPO:-rad-ox/drift}"
force=0
custom_prefix=""
prev=""

for arg in "$@"; do
	if [ "$prev" = "--prefix" ]; then
		custom_prefix=$arg
		prev=""
		continue
	fi
	case "$arg" in
	-h | --help)
		cat <<'EOF'
Usage: sh scripts/install-cli.sh [--force] [install.sh options...]

Downloads, verifies (SHA256SUMS + OpenSSH signature), and installs the matching DRIFT release binary
and bridges for Linux (x86_64) or macOS (arm64 / x86_64) from GitHub Releases.
Additional options (--prefix DIR, --no-maven, --hooks, --dry-run, ...) are
forwarded to the release package's install.sh with --no-skill.
EOF
		exit 0
		;;
	--force)
		force=1
		;;
	--prefix)
		prev="--prefix"
		;;
	--prefix=*)
		custom_prefix=${arg#--prefix=}
		;;
	esac
done

n=$#
i=0
while [ "$i" -lt "$n" ]; do
	arg=$1
	shift
	if [ "$arg" != "--force" ]; then
		set -- "$@" "$arg"
	fi
	i=$((i + 1))
done

if [ "$force" = 0 ]; then
	if [ -n "$custom_prefix" ]; then
		if [ -x "$custom_prefix/bin/drift" ]; then
			"$custom_prefix/bin/drift" version
			exit 0
		fi
	elif command -v drift >/dev/null 2>&1; then
		drift version
		exit 0
	elif [ -x "${HOME:-}/.local/bin/drift" ]; then
		"$HOME/.local/bin/drift" version
		exit 0
	fi
fi

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
ver=${DRIFT_VERSION:-}
if [ -z "$ver" ]; then
	if [ -f "$here/VERSION" ]; then
		ver=$(sed -n '1p' "$here/VERSION" | tr -d '\r\n')
	elif [ -f "$here/../../../VERSION" ]; then
		ver=$(sed -n '1p' "$here/../../../VERSION" | tr -d '\r\n')
	elif [ -f "$here/../../VERSION" ]; then
		ver=$(sed -n '1p' "$here/../../VERSION" | tr -d '\r\n')
	else
		ver=$DEFAULT_VERSION
	fi
fi

os=$(uname -s)
arch=$(uname -m)
case "$os:$arch" in
Linux:x86_64 | Linux:amd64) plat="linux-x64" ;;
Darwin:arm64 | Darwin:aarch64) plat="macos-arm64" ;;
Darwin:x86_64) plat="macos-x64" ;;
*)
	printf 'drift: unsupported platform for automatic download: %s %s\n' "$os" "$arch" >&2
	exit 1
	;;
esac

pkg_n="drift-${ver}-${plat}"
base_u=${DRIFT_RELEASE_BASE_URL:-"https://github.com/${REPO}/releases/download/v${ver}"}
base_u=${base_u%/}
signers=""
here_base=${here##*/}
parent_dir=${here%/*}
parent_base=${parent_dir##*/}
grand_dir=${parent_dir%/*}
grand_base=${grand_dir##*/}
if [ -f "$here/RELEASE_SIGNERS" ]; then
	signers="$here/RELEASE_SIGNERS"
elif [ -f "$here/VERSION" ] && [ -f "$here/release/RELEASE_SIGNERS" ] && [ -f "$here/release/release-policy.json" ] && grep -qE '"repository"[[:space:]]*:[[:space:]]*"rad-ox/drift"' "$here/release/release-policy.json"; then
	signers="$here/release/RELEASE_SIGNERS"
elif [ "$here_base" = "install" ] && [ -f "$here/../v.mod" ] && [ -f "$here/../cmd/drift/main.v" ] && grep -qE "^[[:space:]]*name:[[:space:]]*'drift'[[:space:]]*$" "$here/../v.mod"; then
	signers="$here/release/RELEASE_SIGNERS"
elif [ "$here_base" = "scripts" ] && [ "$parent_base" = "drift" ] && { [ "$grand_base" = "skill" ] || [ "$grand_base" = "skills" ]; } && [ -f "$here/../SKILL.md" ] && grep -qE '^name:[[:space:]]*drift$' "$here/../SKILL.md" && [ -f "$here/../../../VERSION" ] && { [ -f "$here/../../../install.sh" ] || [ -f "$here/../../../install.ps1" ]; } && [ -f "$here/../../../release/release-policy.json" ] && grep -qE '"repository"[[:space:]]*:[[:space:]]*"rad-ox/drift"' "$here/../../../release/release-policy.json"; then
	signers="$here/../../../release/RELEASE_SIGNERS"
elif [ -f "$here/../../v.mod" ] && [ -f "$here/../../cmd/drift/main.v" ] && grep -qE "^[[:space:]]*name:[[:space:]]*'drift'[[:space:]]*$" "$here/../../v.mod"; then
	signers="$here/../../install/release/RELEASE_SIGNERS"
fi
if [ -n "$signers" ]; then
	if [ ! -f "$signers" ] || ! grep -qE '^[^#[:space:]]+[[:space:]]+ssh-' "$signers"; then
		signers=""
	fi
fi

tmp_d=$(mktemp -d "${TMPDIR:-/tmp}/drift-cli-dl.XXXXXX")
trap 'rm -rf "$tmp_d"' EXIT INT TERM

curl -fsSL "$base_u/${pkg_n}.tar.gz" -o "$tmp_d/${pkg_n}.tar.gz"
curl -fsSL "$base_u/SHA256SUMS" -o "$tmp_d/SHA256SUMS"
if [ "${DRIFT_ALLOW_UNVERIFIED_DOWNLOAD:-0}" = "1" ]; then
	printf 'drift: WARNING: bypassing OpenSSH signature verification (DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1)\n' >&2
elif [ -n "$signers" ]; then
	if ! command -v ssh-keygen >/dev/null 2>&1; then
		printf 'drift: ssh-keygen not found; cannot verify OpenSSH signature for SHA256SUMS\n' >&2
		exit 1
	fi
	if ! curl -fsSL "$base_u/SHA256SUMS.sig" -o "$tmp_d/SHA256SUMS.sig"; then
		printf 'drift: missing or unreadable OpenSSH signature SHA256SUMS.sig\n' >&2
		exit 1
	fi
	if ! ssh-keygen -Y verify -f "$signers" -I release@rad-ox.github.io -n drift-release -s "$tmp_d/SHA256SUMS.sig" <"$tmp_d/SHA256SUMS" >/dev/null 2>&1; then
		printf 'drift: OpenSSH signature verification failed for SHA256SUMS\n' >&2
		exit 1
	fi
else
	printf 'drift: missing pinned OpenSSH signer trust root (RELEASE_SIGNERS); refusing unverified download (set DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1 to bypass)\n' >&2
	exit 1
fi

(
	cd "$tmp_d"
	pkg_re=$(printf '%s' "$pkg_n" | sed 's/\\/\\\\/g; s/[]^$.*+?(){}|[]/\\&/g')
	cr=$(printf '\r')
	sed "s/${cr}\$//" SHA256SUMS >SHA256SUMS.clean
	grep -E "^[0-9a-fA-F]{64}  ${pkg_re}\\.tar\\.gz$" SHA256SUMS.clean >SHA256SUMS.one || true
	matches=$(wc -l <SHA256SUMS.one | tr -d '[:space:]')
	raw_matches=$(grep -E "(^[^[:blank:]]+(  | \\*|[[:blank:]])${pkg_re}\\.tar\\.gz$|^(\\\\)?SHA256[[:blank:]]*\\(${pkg_re}\\.tar\\.gz\\)[[:blank:]]*=[[:blank:]]*[^[:blank:])=]+$)" SHA256SUMS.clean | wc -l | tr -d '[:space:]' || true)
	if [ "$matches" != "1" ] || [ "$raw_matches" != "1" ]; then
		printf 'drift: expected exactly 1 valid 64-hex SHA256SUMS entry for %s.tar.gz, found %s valid (%s total)\n' "$pkg_n" "$matches" "$raw_matches" >&2
		exit 1
	fi
	if command -v sha256sum >/dev/null 2>&1; then
		sha256sum --quiet -c SHA256SUMS.one
	elif command -v shasum >/dev/null 2>&1; then
		shasum -a 256 --status -c SHA256SUMS.one
	else
		printf 'drift: neither sha256sum nor shasum found to verify %s.tar.gz\n' "$pkg_n" >&2
		exit 1
	fi
) || {
	printf 'drift: downloaded archive %s.tar.gz failed SHA256SUMS verification\n' "$pkg_n" >&2
	exit 1
}

tar -xzf "$tmp_d/${pkg_n}.tar.gz" -C "$tmp_d"
"$tmp_d/${pkg_n}/install.sh" --no-skill "$@"
