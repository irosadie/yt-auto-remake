import math
import os
import subprocess
from typing import List, Tuple

try:
    # Preferred MoviePy v2 API
    from moviepy import VideoFileClip, concatenate_videoclips, vfx  # type: ignore
    _HAS_VFX = True
except Exception:
    # Fallback for older MoviePy v1 API
    from moviepy.editor import VideoFileClip, concatenate_videoclips  # type: ignore
    vfx = None  # no vfx module in old API
    _HAS_VFX = False


def _validate_video_file(video_path: str) -> bool:
    """Validate video file using ffprobe to check if it's not corrupt."""
    try:
        result = subprocess.run(
            [
                'ffprobe', '-v', 'error',
                '-select_streams', 'v:0',
                '-show_entries', 'stream=codec_name,duration',
                '-of', 'default=noprint_wrappers=1',
                video_path
            ],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        # If ffprobe returns error or empty output, video is corrupt
        if result.returncode != 0 or not result.stdout.strip():
            return False
        
        # Check if we can read basic stream info
        if 'codec_name' not in result.stdout:
            return False
            
        return True
        
    except Exception:
        return False


def _resize_crop_to_fill(clip, target_w: int, target_h: int):
    """
    Scale and center-crop to exactly fill target WxH without distortion.
    """
    w, h = clip.size
    scale = max(target_w / w, target_h / h)
    # MoviePy v2 uses fx(vfx.resize, ...) or direct .resized() for immutable operation
    try:
        resized = clip.resized(scale)
    except AttributeError:
        # Fallback for older API
        resized = clip.resize(scale)
    x_center = resized.w / 2
    y_center = resized.h / 2
    x1 = int(max(0, x_center - target_w / 2))
    y1 = int(max(0, y_center - target_h / 2))
    x2 = int(x1 + target_w)
    y2 = int(y1 + target_h)
    # MoviePy v2: use fx(vfx.crop, ...) instead of .crop()
    try:
        return resized.cropped(x1=x1, y1=y1, x2=x2, y2=y2)
    except AttributeError:
        # Fallback for older API
        return resized.crop(x1=x1, y1=y1, x2=x2, y2=y2)


# (module sentinel removed)

def build_background(
    clip_paths: List[Tuple[str, float]],
    output_path: str,
    target_duration: float,
    width: int,
    height: int,
    fps: int,
    transition: float = 0.6,
) -> str:
    """
    Build a stitched background video using ffmpeg (fast) instead of MoviePy (slow).
    Scale, concatenate with crossfade transitions, shuffle clips, and trim to target_duration.
    Returns the path to the produced video file.
    Automatically filters out corrupt videos.
    """
    import subprocess
    import tempfile
    import random
    
    if not clip_paths:
        raise ValueError("No clips provided to build_background")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    
    # Validate clips and filter out corrupt ones
    valid_clips = []
    for path, dur in clip_paths:
        if _validate_video_file(path):
            valid_clips.append((path, dur))
        else:
            print(f"   ⚠️  Skipping corrupt video: {os.path.basename(path)}")
    
    if not valid_clips:
        raise ValueError("No valid video clips after filtering corrupt files")
    
    if len(valid_clips) < len(clip_paths):
        print(f"   ⚠️  Filtered out {len(clip_paths) - len(valid_clips)} corrupt video(s)")
    
    # Calculate total duration needed and loop clips with random shuffle if necessary
    total_clip_duration = sum(dur for _, dur in valid_clips)
    
    # First batch: shuffle all clips
    clip_paths_shuffled = valid_clips.copy()
    random.shuffle(clip_paths_shuffled)
    
    # If clips are not enough to cover target duration, loop them with random shuffle
    if total_clip_duration < target_duration:
        print(f"   🔄 Clips duration ({total_clip_duration:.1f}s) < target ({target_duration:.1f}s)")
        print(f"   🔀 Looping clips with random shuffle (no duplicates per batch)...")
        
        extended_clips = clip_paths_shuffled.copy()
        current_duration = total_clip_duration
        batch_num = 2
        
        while current_duration < target_duration + 60:  # Add 60s buffer
            # Create new batch: shuffle all valid clips again (no duplicates within batch)
            new_batch = valid_clips.copy()
            random.shuffle(new_batch)
            extended_clips.extend(new_batch)
            current_duration += total_clip_duration
            print(f"      Batch {batch_num}: +{len(new_batch)} clips (total duration: {current_duration:.1f}s)")
            batch_num += 1
        
        clip_paths_shuffled = extended_clips
        print(f"   ✓ Extended to {len(clip_paths_shuffled)} clips in {batch_num-1} batches")
    else:
        print(f"   ✓ Shuffled {len(clip_paths_shuffled)} clips for variety")
    
    # To avoid ffmpeg resource limits and freeze issues, use simple concat demuxer
    # instead of complex xfade filter chains
    print(f"   🎬 Concatenating {len(clip_paths_shuffled)} clips...")
    
    # Detect CPU cores for multi-threading
    import multiprocessing
    threads = multiprocessing.cpu_count()
    
    # Try hardware acceleration first (macOS VideoToolbox)
    hw_accel = []
    try:
        # Check if videotoolbox is available (macOS)
        test_cmd = ["ffmpeg", "-hide_banner", "-hwaccels"]
        result_hwaccel = subprocess.run(test_cmd, capture_output=True, text=True)
        if "videotoolbox" in result_hwaccel.stdout:
            hw_accel = ["-hwaccel", "videotoolbox"]
            print(f"   🚀 Using VideoToolbox hardware acceleration")
    except:
        pass
    
    # Create concat demuxer file list
    concat_list = os.path.join(os.path.dirname(output_path), "concat_list.txt")
    with open(concat_list, 'w') as f:
        for path, dur in clip_paths_shuffled:
            # Use absolute path
            abs_path = os.path.abspath(path)
            f.write(f"file '{abs_path}'\n")
    
    try:
        # Simple concat with re-encode for consistency
        cmd = [
            "ffmpeg", "-y",
            *hw_accel,
            "-f", "concat",
            "-safe", "0",
            "-i", concat_list,
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-threads", str(threads),
            "-t", str(target_duration),
            output_path,
        ]
        print(f"   🎬 Running ffmpeg concat with {threads} threads...")
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg concatenation failed with code {result.returncode}")
    finally:
        # Clean up
        if os.path.exists(concat_list):
            os.unlink(concat_list)
    
    return output_path
