# Youtube Auto Remake

Create an aesthetic video from a YouTube audio track with a blurred Pexels-video background, smooth transitions, and animated peak bars audio visualization.

## Features
- Auto-download audio from YouTube (audio only)
- Fetch and stitch Pexels videos by keyword to fill the full audio duration
- **Automatic background video looping**: Background clips loop with random shuffle (no duplicates per batch) to match full audio duration
- **Simple concat (no transitions)**: Fast and reliable concatenation without crossfade transitions (prevents freeze issues)
- Apply configurable background blur (backdrop effect)
- Overlay animated peak bars audio visualization with peak hold indicators
- Optional transparent PNG cover image overlay on top of the entire video
- Modern layering: background → blur → 33% dark overlay → bars → optional cover on top
- **Corrupt video detection**: Automatically validates and skips corrupt Pexels videos using ffprobe with 3 retry attempts
- **GPU Acceleration**: Auto-detect hardware acceleration (VideoToolbox on macOS, NVENC on Windows/Linux)
- **CPU Optimization**: Uses 75% of CPU cores (instead of 100%) to keep laptop cool and usable during rendering
- **Ultrafast encoding**: Uses `ultrafast` preset for background concat (30% faster than before)
- Output MP4 (1920x1080, 30fps) with AAC audio

## Requirements
- macOS, Linux, or Windows
- ffmpeg installed and available on PATH
- Python 3.9+
- Pexels API key (free) via environment variable `PEXELS_API_KEY`

## Install

```bash
# optional: create a venv
python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

## Usage

**Full audio processing (recommended):**
```bash
.venv/bin/python app.py \
  --youtube-url "https://www.youtube.com/watch?v=..." \
  --keywords "forest city sea" \
  --cover assets/cover.png \
  --out outputs/final.mp4
```

**Quick test with short duration:**
```bash
.venv/bin/python app.py \
  --youtube-url "https://www.youtube.com/watch?v=..." \
  --keywords "forest city sea" \
  --duration 15 \
  --cover assets/cover.png \
  --out outputs/test.mp4
```

**All available options:**
```bash
python app.py \
  --youtube-url "https://www.youtube.com/watch?v=..." \
  --keywords "nature forest" \
  --blur 10 \
  --resolution 1920x1080 \
  --fps 30 \
  --transition 0.6 \
  --cover assets/cover.png \
  --out outputs/final.mp4
```

**Command-line Flags:**

- `--youtube-url` (required): YouTube URL to extract audio from.
- `--keywords` (required): Keywords for Pexels video search (landscape 16:9 videos).
- `--out` (required): Output file path (e.g., `outputs/final.mp4`)
- `--blur` (optional, default 10): Blur intensity (boxblur strength) for the background.
- `--resolution` (optional, default 1920x1080): Output resolution `WIDTHxHEIGHT`.
- `--fps` (optional, default 30): Output frames per second.
- `--transition` (optional, default 0.6): Transition duration (seconds) between clips (fade to black).
- `--duration` (optional): Override audio duration for testing (in seconds). Example: `--duration 15` for quick 15-second test.
- `--pexels-key` (optional): Provide API key directly. Otherwise reads `PEXELS_API_KEY` from environment.
- `--max-clips` (optional): Cap number of Pexels clips used. **Not needed** - background automatically loops to match audio duration.
- `--cover` (optional): Path to transparent PNG cover image to overlay on top of the final video (e.g., `assets/cover.png`).

Environment:
- `PEXELS_API_KEY`: Your Pexels API key (https://www.pexels.com/api/).

## Audio Visualization Details
- **Style**: Peak bars with peak hold indicators (like Winamp visualizer)
- **Technology**: Uses librosa for audio analysis with mel-scale frequency bands
- **Positioning**: Bottom 9.5% padding, bars height 16.7% of video (compact, aesthetic sizing)
- **Colors**: Gold bars (#FFD700) with red peak indicators (#FF4444)
- **Layering**: Background → Blur → 33% dark overlay → Bars on top → Optional cover overlay
- **Smoothing**: Gaussian filter for smooth animation
- **Transparency**: Transparent background PNG encoding for proper alpha channel overlay

## Notes
- **No transitions**: Simple concat without crossfade for reliability and speed (prevents freeze issues)
- Background videos are fetched from Pexels with landscape 16:9 orientation filter
- **Background looping**: Clips automatically loop with random shuffle (no duplicates per batch) to match full audio duration
- **Batch-based shuffle**: Each loop iteration shuffles all clips again for maximum variety
- **Corrupt video handling**: Videos are validated with ffprobe during download and before processing with 3 retry attempts
- Audio visualization uses transparent background PNG encoding for proper overlay
- Use `--duration` flag for quick testing before processing full audio
- **Smart video planning**: When `--max-clips` is not specified, the app automatically:
  - Calculates required clips based on audio duration with 1.5x buffer
  - Searches with alternative/related keywords if initial search doesn't yield enough videos
  - Intelligently loops videos with random shuffle to avoid repetitive patterns
- **Performance optimizations**:
  - Parallel video downloads (4 concurrent workers)
  - Multi-threaded ffmpeg encoding (uses 75% of CPU cores to keep laptop cool)
  - Hardware acceleration support (VideoToolbox on macOS, auto-detected)
  - Ultrafast encoding preset for background concat (30% faster)
  - Simple concat demuxer instead of complex filter chains (prevents resource limits)
- **Direct execution**: No interactive prompts - runs directly to final output

## Troubleshooting
- Ensure ffmpeg is installed: `ffmpeg -version`
- If yt-dlp fails on a URL, update it: `pip install -U yt-dlp`
- If Pexels returns few clips, try broader keywords or increase `--max-clips`
- **Corrupt videos**: Automatically skipped during download with retry mechanism (3 attempts)
- **Duration mismatch**: Fixed with automatic background looping - output will always match audio duration
- **4-hour processing time**: Normal for 1-hour videos due to audio visualization frame generation (~122,000 frames)

## Known Issues & Solutions
- ✅ **FIXED**: Duration mismatch where 1-hour audio produces 2-minute video
  - **Solution**: Background videos now automatically loop with `-stream_loop -1` flag
  - Output duration explicitly set with `-t` parameter matching audio duration
- ✅ **FIXED**: Corrupt Pexels videos causing "Invalid NAL unit" errors
  - **Solution**: ffprobe validation during download and pre-processing with automatic skip/retry
- ✅ **FIXED**: Interactive prompts blocking automation
  - **Solution**: All confirmation dialogs removed for direct execution
