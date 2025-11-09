"""
Auto Video Generator - Utility Modules
"""

from .downloader import download_youtube_audio
from .pexels_client import search_videos, search_videos_with_fallback, plan_video_downloads, download_videos
from .video_edit import build_background
from .ffmpeg_utils import ensure_ffmpeg
from .bar_visualizer import generate_bars_with_peak_hold

__all__ = [
    'download_youtube_audio',
    'search_videos',
    'search_videos_with_fallback',
    'plan_video_downloads',
    'download_videos',
    'build_background',
    'ensure_ffmpeg',
    'generate_bars_with_peak_hold',
]
