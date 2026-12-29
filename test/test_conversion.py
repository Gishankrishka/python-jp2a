import re
from pathlib import Path

import pytest
from PIL import Image

import jp2a
from jp2a import jp2a as jp2a_mod

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
SAMPLE_IMAGE = ASSETS_DIR / "ss.png"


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

    def test_border_ansi_highres(self):
        img = _make_image(12, 8)
        out = jp2a.image_to_ascii(
            img, width=10, height=4, color=True, highres=True, border=True
        )
        lines = out.splitlines()
        assert lines[0] == "+" + "-" * 10 + "+"
        assert lines[-1] == lines[0]
        assert len(lines) == 4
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
        assert len(lines) == 4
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

        dark_html = jp2a.image_to_ascii(
            _make_image(4, 2, color=(0, 0, 0, 255)),
            width=3,
            height=1,
            charset=charset,
            html=True,
        )
        assert "&lt;&lt;&lt;" in dark_html


class TestConversionModes:
    def test_none_image_returns_error_string(self):
        assert jp2a.image_to_ascii(None) == "Error: No image to convert."

    def test_invert_plain_symmetry(self):
        black = _make_image(4, 2, color=(0, 0, 0, 255))
        white = _make_image(4, 2, color=(255, 255, 255, 255))

        assert jp2a.image_to_ascii(black, width=4, height=1) == "...."
        assert jp2a.image_to_ascii(white, width=4, height=1) == "MMMM"
        assert jp2a.image_to_ascii(black, width=4, height=1, invert=True) == "MMMM"
        assert jp2a.image_to_ascii(white, width=4, height=1, invert=True) == "...."

    def test_invert_highres_color(self):
        black = _make_image(2, 2, color=(0, 0, 0, 255))
        out = jp2a.image_to_ascii(
            black, width=2, height=2, color=True, highres=True, invert=True
        )
        assert "38;2;255;255;255m" in out
        assert "48;2;255;255;255m" in out

    def test_highres_grayscale_half_blocks(self):
        img = Image.new("RGBA", (2, 2), (0, 0, 0, 255))
        img.putpixel((0, 0), (255, 255, 255, 255))  # top brighter -> ▀
        img.putpixel((1, 1), (255, 255, 255, 255))  # bottom brighter -> ▄
        out = jp2a.image_to_ascii(img, width=2, height=2, color=False, highres=True)
        assert out == "▀▄"

        out_inv = jp2a.image_to_ascii(
            img, width=2, height=2, color=False, highres=True, invert=True
        )
        assert out_inv == "▄▀"

    def test_highres_odd_height_handles_last_row(self):
        img = _make_image(4, 3, color=(255, 255, 255, 255))
        out = jp2a.image_to_ascii(img, width=4, height=3, color=True, highres=True)
        lines = out.splitlines()
        assert len(lines) == 2
        assert "▀" in lines[0]
        assert "M" in lines[1]

    def test_flipx_and_flipy(self):
        img = Image.new("RGBA", (2, 2), (0, 0, 0, 255))
        img.putpixel((0, 0), (255, 255, 255, 255))  # top-left bright

        normal = jp2a.image_to_ascii(img, width=2, height=2)
        assert normal == "M.\n.."

        flipped_x = jp2a.image_to_ascii(img, width=2, height=2, flipx=True)
        assert flipped_x == ".M\n.."

        flipped_y = jp2a.image_to_ascii(img, width=2, height=2, flipy=True)
        assert flipped_y == "..\nM."

        flipped_both = jp2a.image_to_ascii(
            img, width=2, height=2, flipx=True, flipy=True
        )
        assert flipped_both == "..\n.M"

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

        out_inv = jp2a.image_to_ascii(
            img, width=20, height=20, edges_only=True, invert=True
        )
        assert "M" in out_inv

    def test_fill_adds_background_color(self):
        img = _make_image(2, 1, color=(10, 20, 30, 255))
        ansi_fill = jp2a.image_to_ascii(img, width=2, height=1, color=True, fill=True)
        assert "\033[48;2;10;20;30m" in ansi_fill

        html_fill = jp2a.image_to_ascii(
            img, width=2, height=1, color=True, html=True, fill=True
        )
        assert "background-color:rgb(10,20,30)" in html_fill

        # fill=True without color has no ANSI background escape
        plain_fill = jp2a.image_to_ascii(img, width=2, height=1, color=False, fill=True)
        assert "\033[" not in plain_fill

    def test_alpha_transparency_treated_as_black(self):
        img = _make_image(2, 2, color=(255, 255, 255, 0))
        out = jp2a.image_to_ascii(img, width=2, height=1)
        assert out == ".."

        out_hr = jp2a.image_to_ascii(img, width=2, height=2, color=True, highres=True)
        assert "38;2;0;0;0m" in out_hr
        assert "48;2;0;0;0m" in out_hr

    def test_non_rgba_image_modes(self):
        for mode, color in [("RGB", (100, 150, 200)), ("L", 128), ("P", 0)]:
            img = Image.new(mode, (4, 4), color)
            out = jp2a.image_to_ascii(img, width=4, height=2)
            assert len(out.splitlines()) == 2

    def test_highres_aspect_ratio_matches_normal(self):
        img = _make_image(100, 100)
        normal = jp2a.image_to_ascii(img, width=80)
        highres = jp2a.image_to_ascii(img, width=80, highres=True)
        assert len(normal.splitlines()) == len(highres.splitlines())

    def test_default_dimensions_and_height_only(self):
        img = _make_image(100, 100)
        default_out = jp2a.image_to_ascii(img)
        assert len(default_out.splitlines()[0]) == 80

        height_out = jp2a.image_to_ascii(img, height=20)
        assert len(height_out.splitlines()) == 20

    def test_size_parsing_and_validation(self):
        img = _make_image(10, 10)
        out = jp2a.image_to_ascii(img, size="6X3")
        lines = out.splitlines()
        assert len(lines) == 3
        assert len(lines[0]) == 6

        for bad in ("bad", "10", "0x5", "-2x4", "10x20x30", "10xabc"):
            with pytest.raises(ValueError):
                jp2a.image_to_ascii(img, size=bad)

        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, width=0)
        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, height=-3)
        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, width=5, height=0)
        with pytest.raises(ValueError):
            jp2a.image_to_ascii(img, charset="")

    def test_calculate_and_fit_to_terminal_helpers(self):
        with pytest.raises(ValueError):
            jp2a_mod._calculate_dimensions(0, 10)
        with pytest.raises(ValueError):
            jp2a_mod._fit_to_terminal(10, 0, 80, 24)

        w, h = jp2a_mod._fit_to_terminal(100, 400, 80, 24, highres=False, border=True)
        assert 1 <= w <= 78
        assert 1 <= h <= 21

        w_hr, h_hr = jp2a_mod._fit_to_terminal(
            100, 400, 80, 24, highres=True, border=True
        )
        assert 1 <= w_hr <= 78
        assert 1 <= h_hr <= 42

        w_wide, h_wide = jp2a_mod._fit_to_terminal(
            400, 50, 80, 24, highres=False, border=False
        )
        assert w_wide == 80
        assert 1 <= h_wide <= 23

    def test_convert_to_ascii_functional_api(self):
        assert SAMPLE_IMAGE.exists()
        out = jp2a.convert_to_ascii(
            str(SAMPLE_IMAGE), width=30, highres=True, border=True
        )
        lines = out.splitlines()
        assert lines[0] == "+" + "-" * 30 + "+"
        assert lines[-1] == lines[0]
        assert "\033[38;2;" in out  # highres auto-enables color

        assert jp2a.convert_to_ascii("/nonexistent/file.png") == "Error: Cannot load image."
