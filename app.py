import argparse
import os
import re
import sys
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Tuple

from dotenv import load_dotenv, find_dotenv
from pathlib import Path

from utils import (
    download_youtube_audio,
    search_videos,
    search_videos_with_fallback,
    plan_video_downloads,
    download_videos,
    build_background,
    ensure_ffmpeg,
    generate_bars_with_peak_hold,
)


@dataclass
class Resolution:
    width: int
    height: int


def parse_resolution(s: str) -> Resolution:
    m = re.match(r"^(\d+)[xX](\d+)$", s.strip())
    if not m:
        raise argparse.ArgumentTypeError("Resolution must be like 1920x1080")
    return Resolution(int(m.group(1)), int(m.group(2)))


def main():
    # Load .env in current working directory, then also try package-local .env
    load_dotenv(find_dotenv(usecwd=True))
    pkg_env = Path(__file__).with_name('.env')
    if pkg_env.exists():
        load_dotenv(pkg_env, override=False)

    parser = argparse.ArgumentParser(description="Create a video from YouTube audio and Pexels clips.")
    parser.add_argument("--youtube-url", required=True, help="YouTube URL to extract audio from")
    parser.add_argument("--keywords", required=True, help="Keywords for Pexels video search")
    parser.add_argument("--blur", type=int, default=10, help="Background blur strength (boxblur)")
    parser.add_argument("--resolution", type=parse_resolution, default=parse_resolution("1920x1080"), help="Output resolution WIDTHxHEIGHT")
    parser.add_argument("--fps", type=int, default=30, help="Output frames per second")
    parser.add_argument("--transition", type=float, default=0.6, help="Transition duration (seconds) between clips")
    parser.add_argument("--out", default="outputs/final.mp4", help="Output MP4 path")
    parser.add_argument("--pexels-key", default=os.getenv("PEXELS_API_KEY"), help="Pexels API key (or env PEXELS_API_KEY)")
    parser.add_argument("--max-clips", type=int, default=None, help="Max Pexels clips to use (default: auto-calculate based on audio duration)")
    parser.add_argument("--cookies", default=None, help="Path to cookies.txt for yt-dlp (optional)")
    parser.add_argument("--duration", type=float, default=None, help="Override output duration in seconds (for testing)")
    parser.add_argument("--cover", default=None, help="Path to transparent PNG cover image to overlay on top (optional)")

    args = parser.parse_args()

    if not args.pexels_key:
        print("ERROR: PEXELS_API_KEY not provided. Use --pexels-key or set env PEXELS_API_KEY.", file=sys.stderr)
        sys.exit(2)

    # Check ffmpeg early
    try:
        ensure_ffmpeg()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    # Use persistent folders instead of tempfile for easier debugging and reuse
    base_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(base_dir, "downloads", "audios")
    clips_dir = os.path.join(base_dir, "downloads", "assets")
    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(clips_dir, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="autovideo_") as workdir:

        print("1) Downloading YouTube audio…")
        audio_path, audio_dur = download_youtube_audio(args.youtube_url, audio_dir, cookies=args.cookies)
        print(f"   ✓ Audio downloaded: {os.path.basename(audio_path)} (duration: {audio_dur:.1f}s)")
        
        # Override duration if --duration flag is set (for testing)
        if args.duration is not None and args.duration > 0:
            print(f"   ⚠ Overriding duration to {args.duration}s (--duration flag)")
            audio_dur = args.duration
        
        if audio_dur <= 0:
            print("WARN: Could not get audio duration; proceeding but final trim may be off.")

        print("2) Searching Pexels videos…")
        # Use intelligent search with fallback if max_clips not specified
        if args.max_clips is None:
            items = search_videos_with_fallback(args.pexels_key, args.keywords, audio_dur, per_page=15, max_pages=3)
        else:
            items = search_videos(args.pexels_key, args.keywords, per_page=15, max_pages=3)
            print(f"   ✓ Found {len(items)} video(s) from Pexels")
        
        if not items:
            print("ERROR: No Pexels videos found for the given keywords.", file=sys.stderr)
            sys.exit(3)

        print("3) Planning background clips…")
        planned = plan_video_downloads(items, audio_dur, args.resolution.width, args.resolution.height, max_clips=args.max_clips)
        if not planned:
            print("ERROR: Could not plan background clips.", file=sys.stderr)
            sys.exit(3)

        print(f"   ✓ Planned {len(planned)} clip(s) to cover ~{int(audio_dur)}s")
        
        print("4) Downloading Pexels clips…")
        local_clips = download_videos(planned, clips_dir)
        print(f"   ✓ Downloaded {len(local_clips)} clip(s)")

        print("5) Building background video (with transitions)…")
        background_raw = os.path.join(workdir, "background_raw.mp4")
        build_background(
            local_clips,
            background_raw,
            target_duration=audio_dur if audio_dur > 0 else sum(d for _, d in planned),
            width=args.resolution.width,
            height=args.resolution.height,
            fps=args.fps,
            transition=args.transition,
        )
        print(f"   ✓ Background video built: {os.path.basename(background_raw)}")

        print("6) Composing final (blur + peakbars audio visualization)…")
        
        # Generate bars visualization with transparent background
        temp_bars_video = os.path.join(workdir, "temp_bars.mp4")
        generate_bars_with_peak_hold(
            audio_path,
            temp_bars_video,
            fps=args.fps,
            duration=audio_dur,
            num_bars=48,  # More bars for smoother look
            color='#FFD700',  # Gold
            peak_color='#FF4444',  # Red
            bg_color='transparent',  # Transparent for clean overlay
            width=args.resolution.width,
            height=args.resolution.height
        )
        
        # Detect CPU cores and hardware acceleration
        import multiprocessing
        threads = multiprocessing.cpu_count()
        
        hw_accel = []
        try:
            test_cmd = ["ffmpeg", "-hide_banner", "-hwaccels"]
            result_hwaccel = subprocess.run(test_cmd, capture_output=True, text=True)
            if "videotoolbox" in result_hwaccel.stdout:
                hw_accel = ["-hwaccel", "videotoolbox"]
                print(f"   🚀 Using hardware acceleration for final composition")
        except:
            pass
        
        # Compose final: blur background + dark overlay (10%) + bars (+ optional cover image on top)
        if args.cover and os.path.exists(args.cover):
            # WITH cover image overlay
            cmd = [
                "ffmpeg", "-y",
                *hw_accel,
                "-i", background_raw,
                "-i", temp_bars_video,
                "-loop", "1", "-i", args.cover,  # Loop cover image
                "-i", audio_path,
                "-filter_complex",
                # 1. Scale and apply smooth blur (backdrop effect)
                f"[0:v]scale={args.resolution.width}:{args.resolution.height},boxblur={args.blur}:2[bg];"
                # 2. Add dark overlay (10% opacity) - z-order layer 1
                f"[bg]drawbox=0:0:{args.resolution.width}:{args.resolution.height}:black@0.33:t=fill[bg_overlay];"
                # 3. Overlay bars on top (z-order layer 2) with alpha channel support
                f"[bg_overlay][1:v]overlay=0:0:format=auto[with_bars];"
                # 4. Scale cover image and overlay on top (z-order layer 3) - transparent PNG
                f"[2:v]scale={args.resolution.width}:{args.resolution.height}[cover];"
                f"[with_bars][cover]overlay=0:0:format=auto[outv]",
                "-map", "[outv]",
                "-map", "3:a:0",  # Use original audio from input 3
                "-c:v", "libx264",
                "-preset", "veryfast",  # Faster preset
                "-profile:v", "high",
                "-pix_fmt", "yuv420p",
                "-r", str(args.fps),
                "-t", str(audio_dur),  # Match audio duration exactly
                "-threads", str(threads),  # Use all cores
                "-c:a", "aac",
                "-b:a", "192k",
                args.out
            ]
        else:
            # WITHOUT cover image overlay
            cmd = [
                "ffmpeg", "-y",
                *hw_accel,
                "-i", background_raw,
                "-i", temp_bars_video,
                "-i", audio_path,
                "-filter_complex",
                # 1. Scale and apply smooth blur (backdrop effect)
                f"[0:v]scale={args.resolution.width}:{args.resolution.height},boxblur={args.blur}:2[bg];"
                # 2. Add dark overlay (10% opacity) - z-order layer 1
                f"[bg]drawbox=0:0:{args.resolution.width}:{args.resolution.height}:black@0.33:t=fill[bg_overlay];"
                # 3. Overlay bars on top (z-order layer 2) with alpha channel support
                f"[bg_overlay][1:v]overlay=0:0:format=auto[outv]",
                "-map", "[outv]",
                "-map", "2:a:0",  # Use original audio from input 2
                "-c:v", "libx264",
                "-preset", "veryfast",  # Faster preset
                "-profile:v", "high",
                "-pix_fmt", "yuv420p",
                "-r", str(args.fps),
                "-t", str(audio_dur),  # Match audio duration exactly
                "-threads", str(threads),  # Use all cores
                "-c:a", "aac",
                "-b:a", "192k",
                args.out
            ]
        print(f"   🎬 Final composition with {threads} threads...")
        subprocess.run(cmd, check=True)
        os.remove(temp_bars_video)
        print(f"   ✓ Final composition complete")

        print(f"\n✅ Done! Output saved to: {args.out}")
        print(f"   Duration: {audio_dur:.1f}s | Resolution: {args.resolution.width}x{args.resolution.height} | Blur: {args.blur}")


if __name__ == "__main__":
    main()
