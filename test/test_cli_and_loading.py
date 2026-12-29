import io
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

import jp2a
from jp2a import jp2a as jp2a_mod

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_IMAGE = REPO_ROOT / "assets" / "ss.png"


def _make_png_bytes(width=8, height=6, color=(200, 100, 50, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _run_cli(*args, stdin_bytes=None):
    return subprocess.run(
        [sys.executable, "-m", "jp2a", *args],
        input=stdin_bytes,
        capture_output=True,
        cwd=str(REPO_ROOT),
    )


class TestImageLoadingAndTerminal:
    def test_load_image_from_local_file(self):
        img = jp2a.load_image(str(SAMPLE_IMAGE))
        assert img is not None
        assert img.mode == "RGBA"
        assert img.width > 0 and img.height > 0

    def test_load_image_from_stdin(self, monkeypatch):
        png_data = _make_png_bytes(4, 3)
        fake_stdin = MagicMock(buffer=io.BytesIO(png_data))
        monkeypatch.setattr(jp2a_mod.sys, "stdin", fake_stdin)
        img = jp2a.load_image("-")
        assert img is not None
        assert (img.width, img.height) == (4, 3)

    def test_load_image_from_url_uses_timeout(self):
        png_data = _make_png_bytes(3, 2)
        with patch("jp2a.jp2a.requests.get") as mock_get:
            mock_resp = MagicMock(content=png_data)
            mock_get.return_value = mock_resp

            img = jp2a.load_image("https://example.com/pic.png")
            assert img is not None
            assert (img.width, img.height) == (3, 2)
            mock_get.assert_called_once_with("https://example.com/pic.png", timeout=30)
            mock_resp.raise_for_status.assert_called_once()

    def test_load_image_missing_logs_to_stderr(self, capsys):
        assert jp2a.load_image("/nonexistent/image.png") is None
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "Error loading image" in captured.err

    def test_get_terminal_size_returns_positive_pair(self):
        cols, lines = jp2a.get_terminal_size()
        assert isinstance(cols, int) and cols > 0
        assert isinstance(lines, int) and lines > 0

    def test_public_exports_do_not_leak_stdlib(self):
        for leaked in ("subprocess", "requests", "argparse", "tempfile", "shutil"):
            assert not hasattr(jp2a, leaked)


class TestCLI:
    def test_version_flag_and_direct_script(self):
        res_mod = _run_cli("--version")
        assert res_mod.returncode == 0
        assert jp2a.VERSION in res_mod.stdout.decode()

        res_short = _run_cli("-V")
        assert res_short.returncode == 0
        assert jp2a.VERSION in res_short.stdout.decode()

        res_direct = subprocess.run(
            [sys.executable, str(REPO_ROOT / "jp2a" / "jp2a.py"), "--version"],
            capture_output=True,
            text=True,
        )
        assert res_direct.returncode == 0
        assert jp2a.VERSION in res_direct.stdout

    def test_no_input_exits_nonzero_with_stderr(self):
        res = _run_cli()
        assert res.returncode == 1
        assert res.stdout == b""
        assert b"no image or video provided" in res.stderr

    def test_missing_image_exits_nonzero(self):
        res = _run_cli("/nonexistent/photo.png")
        assert res.returncode == 1
        assert b"Error loading image" in res.stderr

    def test_empty_charset_exits_nonzero(self):
        res = _run_cli(str(SAMPLE_IMAGE), "--charset", "")
        assert res.returncode == 1
        assert b"charset cannot be empty" in res.stderr

    def test_invalid_size_exits_nonzero(self):
        res = _run_cli(str(SAMPLE_IMAGE), "--size", "not-a-size")
        assert res.returncode == 1
        assert b"Invalid size" in res.stderr

    def test_stdin_and_output_file_with_verbose_and_debug(self, tmp_path):
        out_file = tmp_path / "out.txt"
        res = _run_cli(
            "-",
            "--width",
            "8",
            "--color",
            "--border",
            "--fill",
            "--flipx",
            "--flipy",
            "--invert",
            "--verbose",
            "--debug",
            "--output",
            str(out_file),
            stdin_bytes=_make_png_bytes(16, 12),
        )
        assert res.returncode == 0
        assert out_file.exists()
        content = out_file.read_text(encoding="utf-8")
        assert "+--------+" in content
        assert "\033[48;2;" in content
        stderr_text = res.stderr.decode()
        assert "Loaded image" in stderr_text
        assert "Wrote output" in stderr_text
        assert "Options:" in stderr_text

    def test_output_write_error_exits_nonzero(self, tmp_path):
        bad_out = tmp_path / "nonexistent_dir" / "out.txt"
        res = _run_cli(str(SAMPLE_IMAGE), "--width", "10", "-o", str(bad_out))
        assert res.returncode == 1
        assert b"Error writing output" in res.stderr

    def test_html_edges_fullscreen_and_clear_flags(self):
        res = _run_cli(
            str(SAMPLE_IMAGE),
            "--html",
            "--color",
            "-b",
            "--edges-only",
            "--edge-threshold",
            "40",
            "--fullscreen",
            "--clear",
            "-d",
        )
        assert res.returncode == 0
        out = res.stdout.decode()
        assert "\033[2J\033[H" in out
        assert "<pre " in out and "</pre>" in out
        assert "Terminal:" in res.stderr.decode()

    def test_highres_sample_image(self):
        res = _run_cli(str(SAMPLE_IMAGE), "--width", "20", "--highres", "--border")
        assert res.returncode == 0
        out = res.stdout.decode()
        lines = out.splitlines()
        assert lines[0] == "+" + "-" * 20 + "+"
        assert lines[-1] == lines[0]
        assert "\033[38;2;" in out

    def test_video_without_cv2_gives_helpful_error(self, monkeypatch, capsys):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", False)
        monkeypatch.setattr(sys, "argv", ["jp2a", "sample.mp4"])
        with pytest.raises(SystemExit) as exc:
            jp2a.main()
        assert exc.value.code == 1
        assert "opencv-python" in capsys.readouterr().err

    def test_video_invalid_size_exits_nonzero(self, monkeypatch, capsys):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(sys, "argv", ["jp2a", "sample.mp4", "--size", "bad"])
        with pytest.raises(SystemExit) as exc:
            jp2a.main()
        assert exc.value.code == 1
        assert "Invalid size" in capsys.readouterr().err

    def test_video_cli_forwards_all_flags(self, monkeypatch):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        mock_play = MagicMock()
        monkeypatch.setattr(jp2a_mod, "play_video_ascii", mock_play)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "jp2a",
                "clip.webm",
                "--size",
                "40x20",
                "--color",
                "--charset",
                "@#",
                "--invert",
                "--highres",
                "--flipx",
                "--flipy",
                "--edges-only",
                "--edge-threshold",
                "75",
                "--fill",
                "--border",
                "--clear",
                "--fullscreen",
            ],
        )
        jp2a.main()
        mock_play.assert_called_once_with(
            "clip.webm",
            color=True,
            charset="@#",
            invert=True,
            highres=True,
            flipx=True,
            flipy=True,
            edges_only=True,
            edge_threshold=75.0,
            fill=True,
            border=True,
            clear=True,
            fullscreen=True,
            width=40,
            height=20,
        )
