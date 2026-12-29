import io
import os
import re
import subprocess
import sys
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

import jp2a
from jp2a import jp2a as jp2a_mod


def _make_image(width=20, height=10, color=(128, 64, 32, 255), mode="RGBA"):
    return Image.new(mode, (width, height), color)


def _strip_ansi(text):
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _strip_tags(text):
    return re.sub(r"<[^>]+>", "", text)


class TestBorderAndHtml:
    def test_border_plain(self):
        img = _make_image(12, 8)
        out = jp2a.image_to_ascii(img, width=10, height=4, border=True)
        lines = out.splitlines()
        assert lines[0] == "+" + "-" * 10 + "+"
        assert lines[-1] == lines[0]
        assert len(lines) == 6
        for line in lines[1:-1]:
            assert len(line) == 12
            assert line.startswith("|") and line.endswith("|")

    def test_border_ansi_color(self):
        img = _make_image(12, 8)
        out = jp2a.image_to_ascii(img, width=10, height=4, color=True, border=True)
        lines = out.splitlines()
        assert lines[0] == "+" + "-" * 10 + "+"
        assert lines[-1] == lines[0]
        for line in lines[1:-1]:
            stripped = _strip_ansi(line)
            assert len(stripped) == 12
            assert stripped.startswith("|") and stripped.endswith("|")

    def test_border_html_color(self):
        img = _make_image(12, 8)
        out = jp2a.image_to_ascii(
            img, width=10, height=4, color=True, html=True, border=True
        )
        assert out.startswith("<pre ") and out.endswith("</pre>")
        inner = out[out.index(">") + 1 : -len("</pre>")]
        lines = inner.splitlines()
        assert lines[0] == "+" + "-" * 10 + "+"
        assert lines[-1] == lines[0]
        for line in lines[1:-1]:
            stripped = _strip_tags(line)
            assert len(stripped) == 12
            assert stripped.startswith("|") and stripped.endswith("|")

    def test_border_html_color_highres(self):
        img = _make_image(12, 8)
        out = jp2a.image_to_ascii(
            img, width=8, height=4, color=True, highres=True, html=True, border=True
        )
        inner = out[out.index(">") + 1 : -len("</pre>")]
        lines = inner.splitlines()
        assert lines[0] == "+" + "-" * 8 + "+"
        assert lines[-1] == lines[0]
        assert len(lines) == 4  # top + 2 rows + bottom
        for line in lines[1:-1]:
            stripped = _strip_tags(line)
            assert len(stripped) == 10

    def test_html_escapes_special_chars_plain_and_color(self):
        img = _make_image(4, 2, color=(255, 255, 255, 255))
        charset = "<>&"
        plain_html = jp2a.image_to_ascii(
            img, width=3, height=1, charset=charset, html=True, border=True
        )
        inner_plain = plain_html[plain_html.index(">") + 1 : -len("</pre>")]
        lines_plain = inner_plain.splitlines()
        assert lines_plain[0] == "+---+"
        assert lines_plain[1] == "|&amp;&amp;&amp;|"

        color_html = jp2a.image_to_ascii(
            img, width=3, height=1, charset=charset, html=True, color=True, border=True
        )
        inner_color = color_html[color_html.index(">") + 1 : -len("</pre>")]
        lines_color = inner_color.splitlines()
        assert lines_color[0] == "+---+"
        assert "&amp;" in lines_color[1]


class TestConversionFixes:
    def test_invert_actually_inverts(self):
        black = _make_image(4, 2, color=(0, 0, 0, 255))
        white = _make_image(4, 2, color=(255, 255, 255, 255))

        black_normal = jp2a.image_to_ascii(black, width=4, height=1)
        white_normal = jp2a.image_to_ascii(white, width=4, height=1)
        black_inverted = jp2a.image_to_ascii(black, width=4, height=1, invert=True)
        white_inverted = jp2a.image_to_ascii(white, width=4, height=1, invert=True)

        assert black_normal == "...."
        assert white_normal == "MMMM"
        assert black_inverted == "MMMM"
        assert white_inverted == "...."

    def test_invert_highres_color(self):
        black = _make_image(2, 2, color=(0, 0, 0, 255))
        out = jp2a.image_to_ascii(
            black, width=2, height=2, color=True, highres=True, invert=True
        )
        assert "38;2;255;255;255m" in out
        assert "48;2;255;255;255m" in out

    def test_edges_only_does_not_crash_and_respects_threshold(self):
        img = Image.new("RGBA", (20, 20), (0, 0, 0, 255))
        for x in range(8, 12):
            for y in range(8, 12):
                img.putpixel((x, y), (30, 30, 30, 255))

        out_low = jp2a.image_to_ascii(
            img, width=20, height=20, edges_only=True, edge_threshold=10
        )
        out_high = jp2a.image_to_ascii(
            img, width=20, height=20, edges_only=True, edge_threshold=250
        )
        assert out_low != out_high
        assert out_high.replace("\n", "") == "." * 400
        # Also verify edges_only + invert doesn't crash
        out_inv = jp2a.image_to_ascii(
            img, width=20, height=20, edges_only=True, invert=True
        )
        assert "M" in out_inv

    def test_fill_adds_background_color(self):
        img = _make_image(2, 1, color=(10, 20, 30, 255))
        ansi_fill = jp2a.image_to_ascii(
            img, width=2, height=1, color=True, fill=True
        )
        assert "\033[48;2;10;20;30m" in ansi_fill

        html_fill = jp2a.image_to_ascii(
            img, width=2, height=1, color=True, html=True, fill=True
        )
        assert "background-color:rgb(10,20,30)" in html_fill

    def test_non_rgba_image_input(self):
        rgb_img = Image.new("RGB", (4, 4), (100, 150, 200))
        out = jp2a.image_to_ascii(rgb_img, width=4, height=2)
        assert len(out.splitlines()) == 2

    def test_highres_aspect_ratio_matches_normal(self):
        img = _make_image(100, 100)
        normal = jp2a.image_to_ascii(img, width=80)
        highres = jp2a.image_to_ascii(img, width=80, highres=True)
        # Same number of terminal rows for normal and half-block highres modes
        assert len(normal.splitlines()) == len(highres.splitlines())

    def test_size_parsing_and_validation(self):
        img = _make_image(10, 10)
        out = jp2a.image_to_ascii(img, size="6X3")
        lines = out.splitlines()
        assert len(lines) == 3
        assert len(lines[0]) == 6

        for bad in ("bad", "10", "0x5", "-2x4", "10x20x30"):
            with pytest.raises(ValueError):
                jp2a.image_to_ascii(img, size=bad)

        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, width=0)

        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, charset="")

    def test_fit_to_terminal_clamps_tall_image_and_border(self):
        w, h = jp2a_mod._fit_to_terminal(100, 400, 80, 24, highres=False, border=True)
        assert w <= 78
        assert h <= 21  # 24 - 2 (border) - 1 (prompt margin)

        w_hr, h_hr = jp2a_mod._fit_to_terminal(
            100, 400, 80, 24, highres=True, border=True
        )
        assert w_hr <= 78
        assert h_hr <= 42  # 21 rows * 2 half-block pixels


class TestLoadingAndAudio:
    def test_load_image_uses_timeout_and_logs_errors_to_stderr(self, capsys):
        with patch("jp2a.jp2a.requests.get") as mock_get:
            buf = io.BytesIO()
            _make_image(2, 2).save(buf, format="PNG")
            mock_resp = MagicMock(content=buf.getvalue())
            mock_get.return_value = mock_resp

            img = jp2a.load_image("https://example.com/test.png")
            assert img is not None
            assert img.mode == "RGBA"
            mock_get.assert_called_once_with("https://example.com/test.png", timeout=30)

        missing = jp2a.load_image("/nonexistent/path/image.png")
        assert missing is None
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "Error loading image" in captured.err

    def test_extract_audio_uses_temp_file_and_cleans_up_on_failure(self):
        with patch("jp2a.jp2a.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            result = jp2a.extract_audio_from_video("video.mp4")
            assert result is None
            cmd = mock_run.call_args[0][0]
            assert cmd[0] == "ffmpeg"
            assert "-y" in cmd
            assert "-af" not in cmd
            temp_path = cmd[-3]
            assert not os.path.exists(temp_path)

    def test_build_atempo_filter(self):
        assert jp2a_mod._build_atempo_filter(1.5) == "atempo=1.5"
        assert jp2a_mod._build_atempo_filter(4.0) == "atempo=2.0,atempo=2"
        assert jp2a_mod._build_atempo_filter(0.25) == "atempo=0.5,atempo=0.5"
        with pytest.raises(ValueError):
            jp2a_mod._build_atempo_filter(0)

    def test_play_audio_background_avoids_shell(self):
        mock_proc = MagicMock()
        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffplay"),
            patch("jp2a.jp2a.subprocess.Popen", return_value=mock_proc) as mock_popen,
        ):
            proc = jp2a.play_audio_background('weird "name" $(id).wav')
            assert proc is mock_proc
            args, kwargs = mock_popen.call_args
            assert isinstance(args[0], list)
            assert args[0][0] == "ffplay"
            assert kwargs.get("shell", False) is False


class TestCLI:
    def _run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "jp2a", *args],
            capture_output=True,
            text=True,
        )

    def test_version_matches_pyproject(self):
        res = self._run_cli("--version")
        assert res.returncode == 0
        assert "1.4.1" in res.stdout

    def test_no_input_exits_nonzero_with_stderr(self):
        res = self._run_cli()
        assert res.returncode == 1
        assert res.stdout == ""
        assert "no image or video provided" in res.stderr

    def test_invalid_size_exits_nonzero(self, tmp_path):
        img_path = tmp_path / "t.png"
        _make_image(4, 4).save(img_path)
        res = self._run_cli(str(img_path), "--size", "invalid")
        assert res.returncode == 1
        assert "Invalid size" in res.stderr

    def test_empty_charset_exits_nonzero(self, tmp_path):
        img_path = tmp_path / "t.png"
        _make_image(4, 4).save(img_path)
        res = self._run_cli(str(img_path), "--charset", "")
        assert res.returncode == 1
        assert "charset cannot be empty" in res.stderr

    def test_video_without_cv2_gives_helpful_error(self, monkeypatch, capsys):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", False)
        monkeypatch.setattr(sys, "argv", ["jp2a", "sample.mp4"])
        with pytest.raises(SystemExit) as exc:
            jp2a.main()
        assert exc.value.code == 1
        assert "opencv-python" in capsys.readouterr().err

    def test_public_exports_do_not_leak_stdlib(self):
        assert not hasattr(jp2a, "subprocess")
        assert not hasattr(jp2a, "requests")
        assert not hasattr(jp2a, "argparse")
