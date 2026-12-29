#!/usr/bin/env python3
import argparse
import html as html_lib
import importlib.metadata
import os
import shutil
import subprocess
import sys
import tempfile
import time
from io import BytesIO

import requests
from PIL import Image, ImageFilter, ImageOps

# ------------------- METADATA -------------------
DEFAULT_CHARS = "...',;:clodxkO0KXNWM"
CHAR_ASPECT = 0.55
VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm")

try:
    VERSION = importlib.metadata.version("jp2a")
except importlib.metadata.PackageNotFoundError:
    VERSION = "1.4.1"

COPYRIGHT = "© 2025 Gishan Krishka (https://t.me/KrishDev)"

# ------------------- OPTIONAL VIDEO SUPPORT -------------------
try:
    import cv2

    CV2_AVAILABLE = True
except ImportError:
    cv2 = None
    CV2_AVAILABLE = False


# ------------------- HELPERS -------------------
def _clear_screen(home_only=False):
    if home_only:
        sys.stdout.write("\033[H")
    else:
        sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def _parse_size(size):
    parts = size.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid size '{size}': expected format WxH (e.g., 120x60).")
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError as e:
        raise ValueError(
            f"Invalid size '{size}': width and height must be integers."
        ) from e
    if width <= 0 or height <= 0:
        raise ValueError(
            f"Invalid size '{size}': width and height must be positive integers."
        )
    return width, height


def _calculate_dimensions(
    img_width, img_height, width=None, height=None, size=None, highres=False
):
    if img_width <= 0 or img_height <= 0:
        raise ValueError("Image dimensions must be positive.")

    aspect_ratio = img_height / img_width
    scale = CHAR_ASPECT * (2 if highres else 1)

    if size:
        width, height = _parse_size(size)
    elif width is not None and height is None:
        if width <= 0:
            raise ValueError("Width must be a positive integer.")
        height = max(1, int(aspect_ratio * width * scale))
    elif height is not None and width is None:
        if height <= 0:
            raise ValueError("Height must be a positive integer.")
        width = max(1, int(height / (aspect_ratio * scale)))
    elif width is None and height is None:
        width = 80
        height = max(1, int(aspect_ratio * width * scale))
    else:
        if width <= 0 or height <= 0:
            raise ValueError("Width and height must be positive integers.")

    return width, height


def _fit_to_terminal(
    img_width, img_height, term_w, term_h, highres=False, border=False
):
    if img_width <= 0 or img_height <= 0:
        raise ValueError("Image dimensions must be positive.")

    avail_w = max(1, term_w - (2 if border else 0))
    avail_h_rows = max(1, term_h - (2 if border else 0) - 1)
    max_h = avail_h_rows * (2 if highres else 1)

    aspect_ratio = img_height / img_width
    scale = CHAR_ASPECT * (2 if highres else 1)

    w = avail_w
    h = max(1, int(w * aspect_ratio * scale))
    if h > max_h:
        h = max_h
        w = max(1, min(avail_w, int(h / (aspect_ratio * scale))))

    return w, h


# ------------------- IMAGE LOADING -------------------
def load_image(path_or_url):
    try:
        if path_or_url == "-":
            with Image.open(sys.stdin.buffer) as img:
                return img.convert("RGBA")
        elif path_or_url.startswith(("http://", "https://")):
            resp = requests.get(path_or_url, timeout=30)
            resp.raise_for_status()
            with Image.open(BytesIO(resp.content)) as img:
                return img.convert("RGBA")
        else:
            with Image.open(path_or_url) as img:
                return img.convert("RGBA")
    except Exception as e:
        print(f"Error loading image: {e}", file=sys.stderr)
        return None


# ------------------- TERMINAL SIZE -------------------
def get_terminal_size():
    size = shutil.get_terminal_size(fallback=(80, 24))
    return size.columns, size.lines


# ------------------- ASCII CONVERSION -------------------
def image_to_ascii(
    img,
    width=None,
    height=None,
    size=None,
    color=False,
    charset=DEFAULT_CHARS,
    invert=False,
    highres=False,
    flipx=False,
    flipy=False,
    edges_only=False,
    edge_threshold=50,
    fill=False,
    border=False,
    html=False,
):
    if img is None:
        return "Error: No image to convert."
    if not charset:
        raise ValueError("Charset cannot be empty.")

    img = img.convert("RGBA")
    if flipx:
        img = ImageOps.mirror(img)
    if flipy:
        img = ImageOps.flip(img)

    if edges_only:
        edge_img = img.convert("L").filter(ImageFilter.FIND_EDGES)
        threshold = max(0.0, min(255.0, float(edge_threshold)))
        edge_img = edge_img.point(lambda p: p if p >= threshold else 0)
        img = edge_img.convert("RGBA")

    width, height = _calculate_dimensions(
        img.width, img.height, width=width, height=height, size=size, highres=highres
    )
    img = img.resize((width, height))

    charset_max_idx = len(charset) - 1
    result = []
    step = 2 if highres else 1

    for y in range(0, img.height, step):
        line = ""
        for x in range(img.width):
            if highres and y + 1 < img.height:
                r1, g1, b1, a1 = img.getpixel((x, y))
                r2, g2, b2, a2 = img.getpixel((x, y + 1))
                if a1 < 128:
                    r1 = g1 = b1 = 0
                if a2 < 128:
                    r2 = g2 = b2 = 0
                if invert:
                    r1, g1, b1 = 255 - r1, 255 - g1, 255 - b1
                    r2, g2, b2 = 255 - r2, 255 - g2, 255 - b2
                if html and color:
                    line += (
                        f'<span style="color:rgb({r1},{g1},{b1});'
                        f'background-color:rgb({r2},{g2},{b2})">▀</span>'
                    )
                elif color:
                    line += (
                        f"\033[38;2;{r1};{g1};{b1}m"
                        f"\033[48;2;{r2};{g2};{b2}m▀\033[0m"
                    )
                else:
                    gray1 = (r1 + g1 + b1) / 3
                    gray2 = (r2 + g2 + b2) / 3
                    line += "▀" if gray1 > gray2 else "▄"
            else:
                r, g, b, a = img.getpixel((x, y))
                if a < 128:
                    r = g = b = 0
                gray = (r + g + b) / 3
                if invert:
                    gray = 255 - gray
                char = charset[round((gray / 255) * charset_max_idx)]
                rendered_char = html_lib.escape(char) if html else char
                if html and color:
                    bg_style = f";background-color:rgb({r},{g},{b})" if fill else ""
                    line += (
                        f'<span style="color:rgb({r},{g},{b}){bg_style}">'
                        f"{rendered_char}</span>"
                    )
                elif color:
                    bg_code = f"\033[48;2;{r};{g};{b}m" if fill else ""
                    line += (
                        f"\033[38;2;{r};{g};{b}m{bg_code}{rendered_char}\033[0m"
                    )
                else:
                    line += rendered_char
        if border:
            line = "|" + line + "|"
        result.append(line)

    if border and result:
        top_bottom = "+" + "-" * img.width + "+"
        result.insert(0, top_bottom)
        result.append(top_bottom)

    if html:
        return (
            "<pre style='line-height:90%;font-family:monospace;"
            "background-color:black;color:white;text-align:center;'>"
            + "\n".join(result)
            + "</pre>"
        )
    return "\n".join(result)


# ------------------- FUNCTIONAL API -------------------
def convert_to_ascii(
    image_path_or_url,
    width=None,
    height=None,
    size=None,
    color=False,
    charset=DEFAULT_CHARS,
    invert=False,
    highres=False,
    flipx=False,
    flipy=False,
    edges_only=False,
    edge_threshold=50.0,
    fill=False,
    border=False,
    html=False,
):
    img = load_image(image_path_or_url)
    if img is None:
        return "Error: Cannot load image."
    if highres:
        color = True
    return image_to_ascii(
        img,
        width=width,
        height=height,
        size=size,
        color=color,
        charset=charset,
        invert=invert,
        highres=highres,
        flipx=flipx,
        flipy=flipy,
        edges_only=edges_only,
        edge_threshold=edge_threshold,
        fill=fill,
        border=border,
        html=html,
    )


# ------------------- AUDIO EXTRACTION & PLAYBACK -------------------
def _build_atempo_filter(speed):
    if speed <= 0:
        raise ValueError("Audio speed must be positive.")
    filters = []
    remaining = float(speed)
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:g}")
    return ",".join(filters)


def extract_audio_from_video(video_path, temp_audio_path=None, speed=1.0):
    """Extract audio from video using ffmpeg and optionally adjust speed."""
    created_temp = False
    if temp_audio_path is None:
        fd, temp_audio_path = tempfile.mkstemp(suffix=".wav", prefix="jp2a_audio_")
        os.close(fd)
        created_temp = True

    try:
        cmd = ["ffmpeg", "-y", "-i", video_path, "-vn", "-q:a", "9"]
        if speed != 1.0:
            cmd.extend(["-af", _build_atempo_filter(speed)])
        cmd.extend([temp_audio_path, "-loglevel", "error"])

        result = subprocess.run(cmd, capture_output=True, timeout=60)
        if (
            result.returncode == 0
            and os.path.exists(temp_audio_path)
            and os.path.getsize(temp_audio_path) > 0
        ):
            return temp_audio_path
    except subprocess.TimeoutExpired:
        print("Warning: Audio extraction timed out.", file=sys.stderr)
    except FileNotFoundError:
        print(
            "Warning: FFmpeg not found. Install FFmpeg to enable audio playback.",
            file=sys.stderr,
        )
    except Exception as e:
        print(f"Warning: Audio extraction failed: {e}", file=sys.stderr)

    if created_temp and os.path.exists(temp_audio_path):
        try:
            os.remove(temp_audio_path)
        except OSError:
            pass
    return None


def play_audio_background(audio_path):
    """Play audio in the background using ffplay without invoking a shell."""
    if not shutil.which("ffplay"):
        print(
            "Warning: ffplay not found. Install FFmpeg to enable audio playback.",
            file=sys.stderr,
        )
        return None
    try:
        return subprocess.Popen(
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", audio_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as e:
        print(f"Error playing audio: {e}", file=sys.stderr)
        return None


# ------------------- VIDEO ASCII -------------------
def _describe_video_open_failure(video_path):
    """Return a human-readable reason why a video file could not be opened."""
    if not shutil.which("ffprobe"):
        return None
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                video_path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if res.returncode != 0:
        return "unsupported codec or corrupted file"

    stream_types = {line.strip() for line in res.stdout.splitlines() if line.strip()}
    if "video" not in stream_types:
        if "audio" in stream_types:
            return "no video stream found — audio-only file"
        return "no video stream found"
    return None


def play_video_ascii(
    video_path,
    color=False,
    charset=DEFAULT_CHARS,
    invert=False,
    highres=False,
    flipx=False,
    flipy=False,
    edges_only=False,
    edge_threshold=50.0,
    fill=False,
    border=False,
    clear=True,
    fullscreen=False,
    width=None,
    height=None,
):
    if not CV2_AVAILABLE:
        print(
            "Error: Video support requires opencv-python (pip install 'jp2a[video]').",
            file=sys.stderr,
        )
        return False

    cap = None
    audio_proc = None
    audio_path = None
    try:
        if not os.path.exists(video_path):
            print(f"Video file not found: {video_path}", file=sys.stderr)
            return False

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            reason = _describe_video_open_failure(video_path)
            if reason:
                print(f"Cannot open video: {video_path} ({reason})", file=sys.stderr)
            else:
                print(f"Cannot open video: {video_path}", file=sys.stderr)
            return False

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        print(
            f"Video ASCII mode: {video_path} at {fps:.2f} FPS ({frame_count} frames)",
            file=sys.stderr,
        )

        if highres:
            color = True

        audio_path = extract_audio_from_video(video_path, speed=1.0)
        if audio_path:
            print("Starting audio playback...", file=sys.stderr)
            audio_proc = play_audio_background(audio_path)

        frame_num = 0
        frame_delay = 1.0 / fps
        first_frame = True
        start_time = time.monotonic()

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame).convert("RGBA")

            term_w, term_h = get_terminal_size()
            if fullscreen:
                w, h = _fit_to_terminal(
                    img.width,
                    img.height,
                    term_w,
                    term_h,
                    highres=highres,
                    border=border,
                )
            elif width is not None or height is not None:
                w, h = _calculate_dimensions(
                    img.width, img.height, width=width, height=height, highres=highres
                )
                max_w = max(1, term_w - (2 if border else 0))
                max_h = max(1, term_h - (2 if border else 0) - 1) * (
                    2 if highres else 1
                )
                if w > max_w or h > max_h:
                    w, h = _fit_to_terminal(
                        img.width,
                        img.height,
                        term_w,
                        term_h,
                        highres=highres,
                        border=border,
                    )
            else:
                w, h = _fit_to_terminal(
                    img.width,
                    img.height,
                    term_w,
                    term_h,
                    highres=highres,
                    border=border,
                )

            ascii_frame = image_to_ascii(
                img,
                width=w,
                height=h,
                color=color,
                charset=charset,
                invert=invert,
                highres=highres,
                flipx=flipx,
                flipy=flipy,
                edges_only=edges_only,
                edge_threshold=edge_threshold,
                fill=fill,
                border=border,
            )

            if clear:
                _clear_screen(home_only=not first_frame)
                first_frame = False
            print(ascii_frame)

            frame_num += 1
            target_time = start_time + frame_num * frame_delay
            sleep_time = target_time - time.monotonic()

            if sleep_time > 0.001:
                time.sleep(sleep_time)
            else:
                while sleep_time < -frame_delay:
                    if not cap.grab():
                        return True
                    frame_num += 1
                    target_time = start_time + frame_num * frame_delay
                    sleep_time = target_time - time.monotonic()

    except KeyboardInterrupt:
        print("\nVideo stopped by user.", file=sys.stderr)
    finally:
        if audio_proc is not None and audio_proc.poll() is None:
            audio_proc.terminate()
            try:
                audio_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                audio_proc.kill()
        if cap is not None:
            cap.release()
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                pass
    return True


# ------------------- MAIN -------------------
def main():
    parser = argparse.ArgumentParser(
        description=f"jp2a-like Python ASCII converter\n{COPYRIGHT}",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  jp2a image.png --width 100 --color
  jp2a video.mp4 --fullscreen --highres
""",
    )

    parser.add_argument("image", nargs="?", help="Path, URL, or '-' for stdin")
    parser.add_argument("--width", type=int, help="Output width in chars")
    parser.add_argument("--height", type=int, help="Output height in chars")
    parser.add_argument("--size", type=str, help="Output WxH, e.g., 120x60")
    parser.add_argument("--color", action="store_true", help="Enable ANSI color")
    parser.add_argument("--html", action="store_true", help="Return HTML output")
    parser.add_argument(
        "--charset", type=str, default=DEFAULT_CHARS, help="Custom ASCII set"
    )
    parser.add_argument("--invert", action="store_true", help="Invert brightness")
    parser.add_argument(
        "--highres",
        action="store_true",
        help="Unicode half-block highres (enables color automatically)",
    )
    parser.add_argument("--fullscreen", action="store_true", help="Fit full terminal")
    parser.add_argument("--flipx", action="store_true", help="Flip horizontally")
    parser.add_argument("--flipy", action="store_true", help="Flip vertically")
    parser.add_argument("--edges-only", action="store_true", help="Show edges only")
    parser.add_argument(
        "--edge-threshold", type=float, default=50.0, help="Edge threshold"
    )
    parser.add_argument(
        "--fill", action="store_true", help="Fill background in color mode"
    )
    parser.add_argument("--border", "-b", action="store_true", help="Draw border")
    parser.add_argument(
        "--clear", action="store_true", help="Clear terminal before drawing"
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    parser.add_argument("--debug", "-d", action="store_true", help="Debug info")
    parser.add_argument("--output", "-o", type=str, help="Write output to file")
    parser.add_argument("--version", "-V", action="store_true", help="Print version")

    args = parser.parse_args()

    if args.version:
        print(f"jp2a {VERSION}\n{COPYRIGHT}")
        return

    if args.image is None:
        print("Error: no image or video provided", file=sys.stderr)
        sys.exit(1)

    if not args.charset:
        print("Error: charset cannot be empty", file=sys.stderr)
        sys.exit(1)

    if args.clear:
        _clear_screen()

    is_video = args.image.lower().endswith(VIDEO_EXTENSIONS)
    if is_video:
        if not CV2_AVAILABLE:
            print(
                "Error: Video support requires opencv-python (pip install 'jp2a[video]').",
                file=sys.stderr,
            )
            sys.exit(1)
        video_width, video_height = args.width, args.height
        if args.size:
            try:
                video_width, video_height = _parse_size(args.size)
            except ValueError as e:
                print(f"Error: {e}", file=sys.stderr)
                sys.exit(1)
        ok = play_video_ascii(
            args.image,
            color=args.color,
            charset=args.charset,
            invert=args.invert,
            highres=args.highres,
            flipx=args.flipx,
            flipy=args.flipy,
            edges_only=args.edges_only,
            edge_threshold=args.edge_threshold,
            fill=args.fill,
            border=args.border,
            clear=args.clear,
            fullscreen=args.fullscreen,
            width=video_width,
            height=video_height,
        )
        if not ok:
            sys.exit(1)
        return

    img = load_image(args.image)
    if img is None:
        sys.exit(1)

    if args.verbose or args.debug:
        print(
            f"Loaded image: {args.image} ({img.width}x{img.height})",
            file=sys.stderr,
        )

    width, height = args.width, args.height
    if args.fullscreen and not args.size:
        term_w, term_h = get_terminal_size()
        width, height = _fit_to_terminal(
            img.width,
            img.height,
            term_w,
            term_h,
            highres=args.highres,
            border=args.border,
        )
        if args.debug:
            print(
                f"Terminal: {term_w}x{term_h}, fitted size: {width}x{height}",
                file=sys.stderr,
            )

    if args.highres:
        args.color = True

    try:
        ascii_art = image_to_ascii(
            img,
            width=width,
            height=height,
            size=args.size,
            color=args.color,
            charset=args.charset,
            invert=args.invert,
            highres=args.highres,
            flipx=args.flipx,
            flipy=args.flipy,
            edges_only=args.edges_only,
            edge_threshold=args.edge_threshold,
            fill=args.fill,
            border=args.border,
            html=args.html,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.debug:
        print(
            f"Options: color={args.color}, highres={args.highres}, "
            f"html={args.html}, invert={args.invert}, fill={args.fill}, "
            f"border={args.border}, edges_only={args.edges_only}",
            file=sys.stderr,
        )

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(ascii_art)
            if args.verbose:
                print(f"Wrote output to {args.output}", file=sys.stderr)
        except OSError as e:
            print(f"Error writing output: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        print(ascii_art)


if __name__ == "__main__":
    main()
