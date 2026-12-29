import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import jp2a
from jp2a import jp2a as jp2a_mod

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
SAMPLE_VIDEO = ASSETS_DIR / "Screencast From 2025-08-13 15-45-25.mp4"


class _FakeCV2:
    CAP_PROP_FPS = 5
    CAP_PROP_FRAME_COUNT = 7
    COLOR_BGR2RGB = 4

    def __init__(self, frames, opened=True, fps=30.0):
        self._frames = list(frames)
        self._opened = opened
        self._fps = fps
        self.released = False
        self.grabbed = 0

    def VideoCapture(self, _path):
        cap = self
        return cap

    def isOpened(self):
        return self._opened

    def get(self, prop):
        if prop == self.CAP_PROP_FPS:
            return self._fps
        if prop == self.CAP_PROP_FRAME_COUNT:
            return len(self._frames)
        return 0

    def read(self):
        if self._frames:
            return True, self._frames.pop(0)
        return False, None

    def grab(self):
        self.grabbed += 1
        if self._frames:
            self._frames.pop(0)
            return True
        return False

    def cvtColor(self, frame, _code):
        return frame

    def release(self):
        self.released = True


class TestAudioExtractionAndPlayback:
    def test_build_atempo_filter(self):
        assert jp2a_mod._build_atempo_filter(1.0) == "atempo=1"
        assert jp2a_mod._build_atempo_filter(1.5) == "atempo=1.5"
        assert jp2a_mod._build_atempo_filter(4.0) == "atempo=2.0,atempo=2"
        assert jp2a_mod._build_atempo_filter(0.25) == "atempo=0.5,atempo=0.5"
        with pytest.raises(ValueError):
            jp2a_mod._build_atempo_filter(0)
        with pytest.raises(ValueError):
            jp2a_mod._build_atempo_filter(-1.0)

    def test_extract_audio_temp_file_and_failure_cleanup(self):
        with patch("jp2a.jp2a.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            assert jp2a.extract_audio_from_video("video.mp4") is None
            cmd = mock_run.call_args[0][0]
            assert cmd[0] == "ffmpeg"
            assert "-y" in cmd
            assert "-af" not in cmd
            temp_path = cmd[-3]
            assert not os.path.exists(temp_path)

    def test_extract_audio_explicit_path_and_speed_flag(self, tmp_path):
        out_path = tmp_path / "custom.wav"

        def _fake_run(cmd, **_kwargs):
            Path(cmd[-3]).write_bytes(b"RIFFdata")
            return MagicMock(returncode=0)

        with patch("jp2a.jp2a.subprocess.run", side_effect=_fake_run) as mock_run:
            result = jp2a.extract_audio_from_video(
                "video.mp4", temp_audio_path=str(out_path), speed=1.5
            )
            assert result == str(out_path)
            cmd = mock_run.call_args[0][0]
            assert "-af" in cmd and "atempo=1.5" in cmd

    def test_extract_audio_error_handling(self, capsys):
        with patch(
            "jp2a.jp2a.subprocess.run", side_effect=subprocess.TimeoutExpired("ffmpeg", 60)
        ):
            assert jp2a.extract_audio_from_video("video.mp4") is None
        assert "timed out" in capsys.readouterr().err

        with patch("jp2a.jp2a.subprocess.run", side_effect=FileNotFoundError()):
            assert jp2a.extract_audio_from_video("video.mp4") is None
        assert "FFmpeg not found" in capsys.readouterr().err

        with patch("jp2a.jp2a.subprocess.run", side_effect=RuntimeError("boom")):
            assert jp2a.extract_audio_from_video("video.mp4") is None
        assert "boom" in capsys.readouterr().err

    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
    def test_extract_audio_real_ffmpeg_with_synthetic_video(self, tmp_path):
        video_path = tmp_path / "tone.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=16x16:d=0.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            "-shortest",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(video_path),
            "-loglevel",
            "error",
        ]
        res = subprocess.run(cmd, capture_output=True)
        assert res.returncode == 0, res.stderr.decode(errors="ignore")

        extracted = jp2a.extract_audio_from_video(str(video_path), speed=1.0)
        try:
            assert extracted is not None
            assert os.path.exists(extracted)
            assert os.path.getsize(extracted) > 0
        finally:
            if extracted and os.path.exists(extracted):
                os.remove(extracted)

    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
    def test_extract_audio_real_sample_screencast_no_leftover(self):
        assert SAMPLE_VIDEO.exists()
        extracted = jp2a.extract_audio_from_video(str(SAMPLE_VIDEO))
        try:
            if extracted is not None:
                assert os.path.getsize(extracted) > 0
        finally:
            if extracted and os.path.exists(extracted):
                os.remove(extracted)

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
            assert args[0][-1] == 'weird "name" $(id).wav'
            assert kwargs.get("shell", False) is False

    def test_play_audio_background_missing_and_error(self, capsys):
        with patch("jp2a.jp2a.shutil.which", return_value=None):
            assert jp2a.play_audio_background("a.wav") is None
        assert "ffplay not found" in capsys.readouterr().err

        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffplay"),
            patch("jp2a.jp2a.subprocess.Popen", side_effect=OSError("fail")),
        ):
            assert jp2a.play_audio_background("a.wav") is None
        assert "Error playing audio" in capsys.readouterr().err


class TestVideoPlayback:
    def test_play_video_unavailable_cv2(self, monkeypatch, capsys):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", False)
        assert jp2a.play_video_ascii("video.mp4") is False
        assert "opencv-python" in capsys.readouterr().err

    def test_play_video_missing_file_and_failed_open(self, monkeypatch, tmp_path, capsys):
        fake_cv2 = _FakeCV2([], opened=False)
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "cv2", fake_cv2)

        assert jp2a.play_video_ascii(str(tmp_path / "missing.mp4")) is False
        assert "Video file not found" in capsys.readouterr().err

        dummy = tmp_path / "bad.mp4"
        dummy.write_bytes(b"not a video")
        assert jp2a.play_video_ascii(str(dummy)) is False
        err = capsys.readouterr().err
        assert "Cannot open video" in err

    def test_describe_video_open_failure_reasons(self):
        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffprobe"),
            patch(
                "jp2a.jp2a.subprocess.run",
                return_value=MagicMock(returncode=0, stdout="audio\n"),
            ),
        ):
            assert (
                jp2a_mod._describe_video_open_failure("audio_only.mp4")
                == "no video stream found — audio-only file"
            )

        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffprobe"),
            patch(
                "jp2a.jp2a.subprocess.run",
                return_value=MagicMock(returncode=0, stdout=""),
            ),
        ):
            assert (
                jp2a_mod._describe_video_open_failure("empty.mp4")
                == "no video stream found"
            )

        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffprobe"),
            patch(
                "jp2a.jp2a.subprocess.run",
                return_value=MagicMock(returncode=1, stdout=""),
            ),
        ):
            assert (
                jp2a_mod._describe_video_open_failure("corrupt.mp4")
                == "unsupported codec or corrupted file"
            )

        with patch("jp2a.jp2a.shutil.which", return_value=None):
            assert jp2a_mod._describe_video_open_failure("any.mp4") is None

        with (
            patch("jp2a.jp2a.shutil.which", return_value="/usr/bin/ffprobe"),
            patch(
                "jp2a.jp2a.subprocess.run",
                side_effect=subprocess.TimeoutExpired("ffprobe", 10),
            ),
        ):
            assert jp2a_mod._describe_video_open_failure("slow.mp4") is None

    @pytest.mark.skipif(
        shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
        reason="ffmpeg/ffprobe not installed",
    )
    def test_play_video_reports_audio_only_mp4_with_real_ffprobe(
        self, monkeypatch, tmp_path, capsys
    ):
        audio_mp4 = tmp_path / "audio_only.mp4"
        res = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=0.3",
                "-c:a",
                "aac",
                str(audio_mp4),
                "-loglevel",
                "error",
            ],
            capture_output=True,
        )
        assert res.returncode == 0, res.stderr.decode(errors="ignore")

        fake_cv2 = _FakeCV2([], opened=False)
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "cv2", fake_cv2)

        assert jp2a.play_video_ascii(str(audio_mp4)) is False
        err = capsys.readouterr().err
        assert "no video stream found — audio-only file" in err

    def test_main_exits_nonzero_when_play_video_fails(self, monkeypatch):
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "play_video_ascii", lambda *_a, **_kw: False)
        monkeypatch.setattr(jp2a_mod.sys, "argv", ["jp2a", "broken.mp4"])
        with pytest.raises(SystemExit) as exc:
            jp2a.main()
        assert exc.value.code == 1

    def test_play_video_renders_frames_and_cleans_up_audio(
        self, monkeypatch, tmp_path, capsys
    ):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"fake")
        audio = tmp_path / "temp_audio.wav"
        audio.write_bytes(b"audio")

        fake_cv2 = _FakeCV2(["frame1", "frame2"], opened=True, fps=1000.0)
        fake_img = MagicMock()
        fake_img.width = 40
        fake_img.height = 20
        fake_img.convert.return_value = fake_img

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None

        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "cv2", fake_cv2)
        monkeypatch.setattr(jp2a_mod, "Image", SimpleNamespace(fromarray=lambda _: fake_img))
        monkeypatch.setattr(
            jp2a_mod, "extract_audio_from_video", lambda *_a, **_kw: str(audio)
        )
        monkeypatch.setattr(jp2a_mod, "play_audio_background", lambda _p: mock_proc)
        monkeypatch.setattr(jp2a_mod, "get_terminal_size", lambda: (40, 20))
        monkeypatch.setattr(
            jp2a_mod, "image_to_ascii", lambda *_a, **_kw: "ASCII_FRAME"
        )

        jp2a.play_video_ascii(
            str(video),
            color=False,
            highres=True,
            fullscreen=True,
            border=True,
            clear=True,
        )

        out = capsys.readouterr()
        assert "ASCII_FRAME" in out.out
        assert "\033[2J\033[H" in out.out
        mock_proc.terminate.assert_called_once()
        mock_proc.wait.assert_called_once()
        assert fake_cv2.released is True
        assert not audio.exists()

    def test_play_video_keyboard_interrupt_kills_stuck_audio(
        self, monkeypatch, tmp_path, capsys
    ):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"fake")
        audio = tmp_path / "temp_audio.wav"
        audio.write_bytes(b"audio")

        fake_cv2 = _FakeCV2(["frame1"], opened=True, fps=30.0)
        fake_img = MagicMock(width=20, height=10)
        fake_img.convert.return_value = fake_img

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        mock_proc.wait.side_effect = subprocess.TimeoutExpired("ffplay", 2)

        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "cv2", fake_cv2)
        monkeypatch.setattr(jp2a_mod, "Image", SimpleNamespace(fromarray=lambda _: fake_img))
        monkeypatch.setattr(
            jp2a_mod, "extract_audio_from_video", lambda *_a, **_kw: str(audio)
        )
        monkeypatch.setattr(jp2a_mod, "play_audio_background", lambda _p: mock_proc)
        monkeypatch.setattr(jp2a_mod, "get_terminal_size", lambda: (80, 24))
        monkeypatch.setattr(
            jp2a_mod,
            "image_to_ascii",
            MagicMock(side_effect=KeyboardInterrupt),
        )

        jp2a.play_video_ascii(str(video), width=200, clear=False)

        assert "Video stopped by user" in capsys.readouterr().err
        mock_proc.terminate.assert_called_once()
        mock_proc.kill.assert_called_once()
        assert fake_cv2.released is True
        assert not audio.exists()

    def test_play_video_skips_stale_frames_when_lagging(self, monkeypatch, tmp_path):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"fake")

        fake_cv2 = _FakeCV2(["f1", "f2", "f3"], opened=True, fps=10.0)
        fake_img = MagicMock(width=20, height=10)
        fake_img.convert.return_value = fake_img

        times = iter([0.0, 0.35, 0.36, 0.37, 0.38])
        monkeypatch.setattr(jp2a_mod, "CV2_AVAILABLE", True)
        monkeypatch.setattr(jp2a_mod, "cv2", fake_cv2)
        monkeypatch.setattr(jp2a_mod, "Image", SimpleNamespace(fromarray=lambda _: fake_img))
        monkeypatch.setattr(jp2a_mod, "extract_audio_from_video", lambda *_a, **_kw: None)
        monkeypatch.setattr(jp2a_mod, "get_terminal_size", lambda: (80, 24))
        monkeypatch.setattr(jp2a_mod, "image_to_ascii", lambda *_a, **_kw: "FRAME")
        monkeypatch.setattr(jp2a_mod.time, "monotonic", lambda: next(times))

        jp2a.play_video_ascii(str(video), width=20, clear=False)
        assert fake_cv2.grabbed >= 1
        assert fake_cv2.released is True
