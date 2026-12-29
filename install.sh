#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/Gishankrishka/python-jp2a.git"
OS_RELEASE_FILE="${OS_RELEASE_FILE:-/etc/os-release}"
INSTALL_DIR="${JP2A_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/jp2a}"
VENV_DIR="${INSTALL_DIR}/venv"
BIN_DIR="${JP2A_BIN_DIR:-$HOME/.local/bin}"
BIN_LINK="${BIN_DIR}/jp2a"

INSTALL_VIDEO=1
SKIP_SYSTEM=0
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Auto-detect your Linux distribution, install system dependencies (Python, pip,
venv, git, FFmpeg), and install jp2a into an isolated virtual environment.

Options:
  --no-video      Install image support only (skip opencv-python).
  --skip-system   Skip system package manager installation.
  --dry-run       Print the commands that would run without making changes.
  -h, --help      Show this help message and exit.

Environment overrides:
  JP2A_INSTALL_DIR   Virtualenv base directory (default: ~/.local/share/jp2a)
  JP2A_BIN_DIR       Directory for the jp2a symlink (default: ~/.local/bin)
EOF
}

log() {
    printf '[jp2a-install] %s\n' "$*"
}

warn() {
    printf '[jp2a-install] WARNING: %s\n' "$*" >&2
}

die() {
    printf '[jp2a-install] ERROR: %s\n' "$*" >&2
    exit 1
}

run_cmd() {
    if [[ "$DRY_RUN" -eq 1 ]]; then
        printf '[dry-run]'
        for arg in "$@"; do
            printf ' %q' "$arg"
        done
        printf '\n'
        return 0
    fi
    "$@"
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --no-video)
                INSTALL_VIDEO=0
                ;;
            --skip-system)
                SKIP_SYSTEM=1
                ;;
            --dry-run)
                DRY_RUN=1
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                die "Unknown option: $1 (use --help for usage)"
                ;;
        esac
        shift
    done
}

detect_sudo() {
    if [[ "${EUID:-$(id -u)}" -eq 0 ]]; then
        SUDO=()
    elif command -v sudo >/dev/null 2>&1; then
        SUDO=(sudo)
    elif [[ "$DRY_RUN" -eq 1 ]]; then
        SUDO=(sudo)
    else
        die "Root privileges are required to install system packages, and 'sudo' was not found. Re-run as root or use --skip-system."
    fi
}

DISTRO_ID=""
DISTRO_LIKE=""
DISTRO_NAME=""
PKG_FAMILY=""

read_os_release() {
    DISTRO_ID=""
    DISTRO_LIKE=""
    DISTRO_NAME=""
    if [[ -r "$OS_RELEASE_FILE" ]]; then
        while IFS='=' read -r key value; do
            # Strip comments and blank lines
            [[ -z "$key" || "$key" =~ ^[[:space:]]*# ]] && continue
            # Strip surrounding quotes
            value="${value%\"}"
            value="${value#\"}"
            value="${value%\'}"
            value="${value#\'}"
            case "$key" in
                ID) DISTRO_ID="${value,,}" ;;
                ID_LIKE) DISTRO_LIKE="${value,,}" ;;
                PRETTY_NAME) DISTRO_NAME="$value" ;;
            esac
        done < "$OS_RELEASE_FILE"
    fi
}

classify_family() {
    local token
    for token in $DISTRO_ID $DISTRO_LIKE; do
        case "$token" in
            debian|ubuntu|linuxmint|pop|kali|raspbian|elementary|zorin|mx|parrot|deepin|devuan)
                PKG_FAMILY="apt"
                return 0
                ;;
            fedora|rhel|centos|rocky|almalinux|nobara|ol|amzn|scientific)
                if command -v dnf >/dev/null 2>&1 || [[ "$token" == "fedora" || "$token" == "nobara" ]]; then
                    PKG_FAMILY="dnf"
                else
                    PKG_FAMILY="yum"
                fi
                return 0
                ;;
            arch|manjaro|endeavouros|garuda|cachyos|arcolinux|artix|blackarch)
                PKG_FAMILY="pacman"
                return 0
                ;;
            opensuse|opensuse-tumbleweed|opensuse-leap|suse|sles)
                PKG_FAMILY="zypper"
                return 0
                ;;
            alpine)
                PKG_FAMILY="apk"
                return 0
                ;;
            void)
                PKG_FAMILY="xbps"
                return 0
                ;;
            gentoo)
                PKG_FAMILY="emerge"
                return 0
                ;;
        esac
    done

    # Fallback: detect by available package manager
    if command -v apt-get >/dev/null 2>&1; then
        PKG_FAMILY="apt"
    elif command -v dnf >/dev/null 2>&1; then
        PKG_FAMILY="dnf"
    elif command -v yum >/dev/null 2>&1; then
        PKG_FAMILY="yum"
    elif command -v pacman >/dev/null 2>&1; then
        PKG_FAMILY="pacman"
    elif command -v zypper >/dev/null 2>&1; then
        PKG_FAMILY="zypper"
    elif command -v apk >/dev/null 2>&1; then
        PKG_FAMILY="apk"
    elif command -v xbps-install >/dev/null 2>&1; then
        PKG_FAMILY="xbps"
    elif command -v emerge >/dev/null 2>&1; then
        PKG_FAMILY="emerge"
    else
        PKG_FAMILY=""
        return 1
    fi
}

install_system_deps() {
    detect_sudo
    log "Detected distro: ${DISTRO_NAME:-${DISTRO_ID:-unknown}} (package manager: ${PKG_FAMILY})"

    case "$PKG_FAMILY" in
        apt)
            run_cmd "${SUDO[@]}" apt-get update
            run_cmd "${SUDO[@]}" apt-get install -y python3 python3-pip python3-venv git ffmpeg
            ;;
        dnf)
            run_cmd "${SUDO[@]}" dnf install -y python3 python3-pip git
            if ! run_cmd "${SUDO[@]}" dnf install -y ffmpeg; then
                warn "Could not install ffmpeg automatically (on Fedora/RHEL you may need RPM Fusion)."
            fi
            ;;
        yum)
            run_cmd "${SUDO[@]}" yum install -y python3 python3-pip git
            if ! run_cmd "${SUDO[@]}" yum install -y ffmpeg; then
                warn "Could not install ffmpeg automatically (on CentOS/RHEL you may need EPEL/RPM Fusion)."
            fi
            ;;
        pacman)
            run_cmd "${SUDO[@]}" pacman -Sy --needed --noconfirm python python-pip git ffmpeg
            ;;
        zypper)
            run_cmd "${SUDO[@]}" zypper --non-interactive install python3 python3-pip git ffmpeg
            ;;
        apk)
            run_cmd "${SUDO[@]}" apk add --no-cache python3 py3-pip git ffmpeg
            ;;
        xbps)
            run_cmd "${SUDO[@]}" xbps-install -Sy python3 python3-pip git ffmpeg
            ;;
        emerge)
            run_cmd "${SUDO[@]}" emerge --ask=n --noreplace dev-lang/python dev-python/pip dev-vcs/git media-video/ffmpeg
            ;;
        *)
            die "Unsupported Linux distribution (${DISTRO_NAME:-${DISTRO_ID:-unknown}}). Install python3, pip, venv, git, and ffmpeg manually, then re-run with --skip-system."
            ;;
    esac
}

install_jp2a() {
    if [[ "$DRY_RUN" -eq 0 ]] && ! command -v python3 >/dev/null 2>&1; then
        die "python3 is not available on PATH. Install Python 3.9+ and try again."
    fi

    local script_dir=""
    if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
        script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
    fi

    local target=""
    if [[ -n "$script_dir" && -f "${script_dir}/pyproject.toml" && -d "${script_dir}/jp2a" ]]; then
        if [[ "$INSTALL_VIDEO" -eq 1 ]]; then
            target="${script_dir}[video]"
        else
            target="${script_dir}"
        fi
        log "Installing jp2a from local source: ${target}"
    else
        if [[ "$INSTALL_VIDEO" -eq 1 ]]; then
            target="jp2a[video] @ git+${REPO_URL}"
        else
            target="git+${REPO_URL}"
        fi
        log "Installing jp2a from GitHub: ${target}"
    fi

    run_cmd mkdir -p "$INSTALL_DIR" "$BIN_DIR"
    run_cmd python3 -m venv "$VENV_DIR"
    run_cmd "${VENV_DIR}/bin/python3" -m pip install --upgrade pip setuptools
    run_cmd "${VENV_DIR}/bin/python3" -m pip install --upgrade "$target"
    run_cmd ln -sf "${VENV_DIR}/bin/jp2a" "$BIN_LINK"

    if [[ "$DRY_RUN" -eq 0 ]]; then
        log "Verifying installation..."
        "$BIN_LINK" --version
    fi

    case ":${PATH}:" in
        *":${BIN_DIR}:"*)
            log "Done! Run 'jp2a --help' to get started."
            ;;
        *)
            warn "${BIN_DIR} is not in your PATH."
            log "Add it with: export PATH=\"${BIN_DIR}:\$PATH\""
            log "Or run directly: ${BIN_LINK} --help"
            ;;
    esac
}

main() {
    parse_args "$@"

    if [[ "$(uname -s)" != "Linux" ]]; then
        die "This installer targets Linux distributions (detected: $(uname -s))."
    fi

    if [[ "$SKIP_SYSTEM" -eq 0 ]]; then
        read_os_release
        if ! classify_family; then
            die "Could not detect a supported Linux package manager (${DISTRO_NAME:-${DISTRO_ID:-unknown}}). Install python3, pip, venv, git, and ffmpeg manually, then re-run with --skip-system."
        fi
        install_system_deps
    else
        log "Skipping system package installation (--skip-system)."
    fi

    install_jp2a
}

main "$@"
