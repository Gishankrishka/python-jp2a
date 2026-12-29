import os
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO_ROOT / "install.sh"


def _make_os_release(tmp_path, content):
    os_release = tmp_path / "os-release"
    os_release.write_text(content, encoding="utf-8")
    return os_release


def _run_install(*args, env_overrides=None):
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    return subprocess.run(
        ["bash", str(INSTALL_SH), *args],
        capture_output=True,
        text=True,
        env=env,
    )


def test_install_script_exists_is_executable_and_valid_bash():
    assert INSTALL_SH.exists()
    mode = INSTALL_SH.stat().st_mode
    assert mode & stat.S_IXUSR
    res = subprocess.run(["bash", "-n", str(INSTALL_SH)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_help_and_unknown_option():
    res = _run_install("--help")
    assert res.returncode == 0
    assert "--no-video" in res.stdout
    assert "--skip-system" in res.stdout
    assert "--dry-run" in res.stdout

    bad = _run_install("--definitely-invalid")
    assert bad.returncode != 0
    assert "Unknown option" in bad.stderr


@pytest.mark.parametrize(
    "os_release_text,expected_cmd",
    [
        (
            'ID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Ubuntu 24.04 LTS"\n',
            "apt-get install -y python3 python3-pip python3-venv git ffmpeg",
        ),
        (
            'ID=debian\nPRETTY_NAME="Debian GNU/Linux 12"\n',
            "apt-get install -y python3 python3-pip python3-venv git ffmpeg",
        ),
        (
            'ID=linuxmint\nID_LIKE="ubuntu debian"\nPRETTY_NAME="Linux Mint 22"\n',
            "apt-get install -y python3 python3-pip python3-venv git ffmpeg",
        ),
        (
            'ID=fedora\nPRETTY_NAME="Fedora Linux 41"\n',
            "dnf install -y python3 python3-pip git",
        ),
        (
            'ID=arch\nPRETTY_NAME="Arch Linux"\n',
            "pacman -Sy --needed --noconfirm python python-pip git ffmpeg",
        ),
        (
            'ID=manjaro\nID_LIKE=arch\nPRETTY_NAME="Manjaro Linux"\n',
            "pacman -Sy --needed --noconfirm python python-pip git ffmpeg",
        ),
        (
            'ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"\nPRETTY_NAME="openSUSE Tumbleweed"\n',
            "zypper --non-interactive install python3 python3-pip git ffmpeg",
        ),
        (
            'ID=alpine\nPRETTY_NAME="Alpine Linux v3.20"\n',
            "apk add --no-cache python3 py3-pip git ffmpeg",
        ),
        (
            'ID=void\nPRETTY_NAME="Void Linux"\n',
            "xbps-install -Sy python3 python3-pip git ffmpeg",
        ),
        (
            'ID=gentoo\nPRETTY_NAME="Gentoo Linux"\n',
            "emerge --ask=n --noreplace dev-lang/python dev-python/pip dev-vcs/git media-video/ffmpeg",
        ),
    ],
)
def test_dry_run_detects_distro_and_selects_package_manager(
    tmp_path, os_release_text, expected_cmd
):
    os_release = _make_os_release(tmp_path, os_release_text)
    res = _run_install(
        "--dry-run",
        env_overrides={
            "OS_RELEASE_FILE": str(os_release),
            "JP2A_INSTALL_DIR": str(tmp_path / "jp2a"),
            "JP2A_BIN_DIR": str(tmp_path / "bin"),
        },
    )
    assert res.returncode == 0, res.stderr
    assert expected_cmd in res.stdout
    assert "python3 -m venv" in res.stdout
    assert "[video]" in res.stdout


def test_dry_run_no_video_and_skip_system(tmp_path):
    res = _run_install(
        "--dry-run",
        "--skip-system",
        "--no-video",
        env_overrides={
            "JP2A_INSTALL_DIR": str(tmp_path / "jp2a"),
            "JP2A_BIN_DIR": str(tmp_path / "bin"),
        },
    )
    assert res.returncode == 0, res.stderr
    assert "Skipping system package installation" in res.stdout
    assert "[video]" not in res.stdout
    assert f"ln -sf {tmp_path}/jp2a/venv/bin/jp2a {tmp_path}/bin/jp2a" in res.stdout


def test_unknown_distro_without_known_pkg_manager_fails_cleanly(tmp_path):
    os_release = _make_os_release(tmp_path, 'ID=unknownos\nPRETTY_NAME="Unknown OS"\n')
    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()
    # Keep only basic utilities needed to start bash and run uname/dirname
    for tool in ("bash", "uname", "dirname", "id"):
        found = subprocess.run(["which", tool], capture_output=True, text=True).stdout.strip()
        if found:
            (empty_bin / tool).symlink_to(found)

    res = _run_install(
        "--dry-run",
        env_overrides={
            "OS_RELEASE_FILE": str(os_release),
            "PATH": str(empty_bin),
        },
    )
    assert res.returncode != 0
    assert "Could not detect a supported Linux package manager" in res.stderr


def test_dry_run_works_when_piped_to_bash(tmp_path):
    script_text = INSTALL_SH.read_text(encoding="utf-8")
    env = os.environ.copy()
    env.update(
        {
            "JP2A_INSTALL_DIR": str(tmp_path / "jp2a"),
            "JP2A_BIN_DIR": str(tmp_path / "bin"),
        }
    )
    res = subprocess.run(
        ["bash", "-s", "--", "--dry-run", "--skip-system"],
        input=script_text,
        capture_output=True,
        text=True,
        env=env,
    )
    assert res.returncode == 0, res.stderr
    assert "jp2a[video] @ git+https://github.com/Gishankrishka/python-jp2a.git" in res.stdout
