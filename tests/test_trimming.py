"""Тесты извлечения видеофрагментов."""

import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from video_comment_bot.metadata import get_video_metadata
from video_comment_bot.trimming import extract_video_fragment


def video_fps(video_path: Path) -> Fraction:
    """Прочитать фактическую частоту кадров готового фрагмента."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=avg_frame_rate",
            "-of",
            "csv=p=0",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    return Fraction(result.stdout.strip())


@pytest.fixture
def sample_video(tmp_path: Path) -> Path:
    """Создать тестовое видео со звуковой дорожкой."""
    video_path = tmp_path / "source.mp4"

    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x120:rate=10:duration=6",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=6",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(video_path),
        ],
        check=True,
        timeout=30,
    )

    return video_path


@pytest.mark.parametrize(
    ("timestamp", "expected_duration"),
    [
        (0, 2.0),
        (3, 4.0),
        (5, 3.0),
    ],
)
def test_fragment_duration(
    sample_video: Path,
    tmp_path: Path,
    timestamp: int,
    expected_duration: float,
) -> None:
    """Проверить длительность фрагмента в разных частях видео."""
    fragment = extract_video_fragment(
        video_path=sample_video,
        timestamp=timestamp,
        output_dir=tmp_path / "fragments",
        context_seconds=2.0,
    )

    metadata = get_video_metadata(fragment)

    assert fragment.is_file()
    assert metadata.duration == pytest.approx(expected_duration, abs=0.15)
    assert metadata.width == 160
    assert metadata.height == 120


def test_fragment_preserves_audio(
    sample_video: Path,
    tmp_path: Path,
) -> None:
    """Проверить сохранение аудиодорожки."""
    fragment = extract_video_fragment(
        video_path=sample_video,
        timestamp=3,
        output_dir=tmp_path / "fragments",
    )

    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(fragment),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )

    assert result.stdout.strip() == "audio"
    assert video_fps(fragment) == 10


def test_video_without_audio(tmp_path: Path) -> None:
    """Уменьшить вертикальное видео без звука с сохранением пропорций."""
    video_path = tmp_path / "silent.mp4"

    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x1280:r=30:d=4",
            "-c:v",
            "mpeg4",
            str(video_path),
        ],
        check=True,
        timeout=30,
    )

    fragment = extract_video_fragment(
        video_path=video_path,
        timestamp=2,
        output_dir=tmp_path / "fragments",
        context_seconds=1.0,
    )

    metadata = get_video_metadata(fragment)

    assert metadata.duration == pytest.approx(2.0, abs=0.15)
    assert (metadata.width, metadata.height) == (480, 960)
    assert video_fps(fragment) == 15


def test_unique_fragments(
    sample_video: Path,
    tmp_path: Path,
) -> None:
    """Проверить уникальность файлов и сохранность исходного видео."""
    original_data = sample_video.read_bytes()
    output_dir = tmp_path / "fragments"

    first = extract_video_fragment(sample_video, 2, output_dir)
    second = extract_video_fragment(sample_video, 3, output_dir)

    assert first != second
    assert first.is_file()
    assert second.is_file()
    assert sample_video.read_bytes() == original_data
