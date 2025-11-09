import os
import shutil
import subprocess
from typing import Tuple


def ensure_ffmpeg() -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found on PATH. Please install ffmpeg.")
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe not found on PATH. Please install ffmpeg (includes ffprobe).")


def compose_final(
    background_path: str,
    audio_path: str,
    output_path: str,
    width: int,
    height: int,
    fps: int,
    blur_strength: int = 10,
    spectrum_style: str = "peakbars",
    duration: float = None,
) -> str:
    """
    Compose final video: blur the background and overlay peakbars audio visualization.
    spectrum_style: only "peakbars" (equalizer bars with peak hold) is supported
    duration: target duration in seconds (will limit audio processing)
    """
    # Always use custom Python-based bars with peak hold indicators
    # Will be handled separately with bar_visualizer module
    return None  # Signal to use custom renderer
