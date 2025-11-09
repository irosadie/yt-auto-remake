import os
import re
import subprocess
import tempfile
import json
from typing import Optional, Tuple, List, Dict, Any

from yt_dlp import YoutubeDL


def _safe_filename(title: str) -> str:
    name = re.sub(r"[^0-9a-zA-Z-_]+", "_", title).strip("_")
    return name or "audio"


def _download_progress_hook(d: Dict[str, Any]) -> None:
    """Progress hook for yt-dlp download."""
    if d['status'] == 'downloading':
        pct = d.get('_percent_str', 'N/A')
        speed = d.get('_speed_str', 'N/A')
        eta = d.get('_eta_str', 'N/A')
        print(f"   Downloading: {pct} | Speed: {speed} | ETA: {eta}", end='\r', flush=True)
    elif d['status'] == 'finished':
        print("\n   Download complete, now converting...", flush=True)


def download_youtube_audio(url: str, out_dir: str, cookies: Optional[str] = None) -> Tuple[str, float]:
    """
    Download audio from YouTube as WAV using yt-dlp and return (audio_path, duration_seconds).
    Requires ffmpeg on PATH.
    Skips download if file already exists.
    """
    os.makedirs(out_dir, exist_ok=True)

    # Check if audio already exists
    existing_wavs = [f for f in os.listdir(out_dir) if f.lower().endswith('.wav')]
    if existing_wavs:
        audio_path = os.path.join(out_dir, existing_wavs[0])
        print(f"   ⏩ Skipping download, using existing: {existing_wavs[0]}")
        # Probe duration
        duration = 0.0
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", audio_path,
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
            )
            duration = float(result.stdout.strip())
        except Exception:
            duration = 0.0
        return audio_path, duration

    # Prepare cookies: yt-dlp expects Netscape format. If JSON is detected, convert to Netscape temp file.
    cookiefile_path = None
    if cookies and os.path.exists(cookies):
        cookiefile_path = _ensure_netscape_cookies(cookies, out_dir)

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(out_dir, "%(title)s.%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "192",
            }
        ],
        "prefer_ffmpeg": True,
        "quiet": False,  # Show progress
        "no_warnings": False,
        "progress_hooks": [_download_progress_hook],
    }
    if cookiefile_path:
        ydl_opts["cookiefile"] = cookiefile_path

    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get("title", "audio")
        duration = float(info.get("duration", 0.0))

    base = _safe_filename(title)
    # Find the produced .wav in out_dir
    candidates = [
        f for f in os.listdir(out_dir)
        if f.lower().endswith(".wav") and base.lower() in f.lower()
    ]
    if not candidates:
        # Fallback: search any wav
        candidates = [f for f in os.listdir(out_dir) if f.lower().endswith(".wav")]
    if not candidates:
        raise RuntimeError("Failed to locate downloaded WAV file.")

    audio_path = os.path.join(out_dir, candidates[0])

    # If duration missing, probe with ffprobe
    if duration <= 0:
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", audio_path,
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
            )
            duration = float(result.stdout.strip())
        except Exception:
            duration = 0.0

    return audio_path, duration


def _ensure_netscape_cookies(src_path: str, tmp_dir: str) -> str:
    """
    Ensure the cookies file is Netscape formatted. If it's already Netscape, return as is.
    If JSON-like (Chrome/Firefox export), convert to Netscape and write a temp file in tmp_dir.
    Returns path to a Netscape-formatted cookies file.
    """
    try:
        with open(src_path, "r", encoding="utf-8") as f:
            text = f.read().strip()
    except Exception:
        return src_path

    # Quick detection for Netscape format
    if text.startswith("#") or "Netscape HTTP Cookie File" in text.splitlines()[0:3]:
        return src_path

    # Try parse as JSON
    try:
        data = json.loads(text)
    except Exception:
        # Unknown format; just return original and let yt-dlp handle the error
        return src_path

    # Normalize to a list of cookie dicts
    cookies: List[Dict[str, Any]]
    if isinstance(data, dict) and "cookies" in data and isinstance(data["cookies"], list):
        cookies = data["cookies"]
    elif isinstance(data, list):
        cookies = data
    else:
        # Try another common wrapper key
        for key in ("Cookie", "cookie", "CookieJar", "jar"):
            v = data.get(key) if isinstance(data, dict) else None
            if isinstance(v, list):
                cookies = v
                break
        else:
            return src_path

    out_path = os.path.join(tmp_dir, "cookies_netscape.txt")
    lines = [
        "# Netscape HTTP Cookie File",
        "# This file was generated automatically."
    ]

    def _bool(v: Any) -> bool:
        return bool(v)

    for c in cookies:
        if not isinstance(c, dict):
            continue
        domain = c.get("domain") or c.get("host") or ""
        name = c.get("name") or ""
        value = c.get("value") or ""
        path = c.get("path") or "/"
        secure = _bool(c.get("secure"))
        # Expiry fields vary across exporters
        exp = c.get("expirationDate", c.get("expires", c.get("expiry", 0)))
        try:
            expires = int(exp) if exp is not None else 0
        except Exception:
            try:
                expires = int(float(exp))
            except Exception:
                expires = 0

        # include_subdomains: TRUE if domain begins with '.'
        include_subdomains = domain.startswith(".")
        if not domain:
            # If no domain provided, skip (yt-dlp will likely ignore)
            continue

        line = "\t".join([
            domain,
            "TRUE" if include_subdomains else "FALSE",
            path,
            "TRUE" if secure else "FALSE",
            str(expires),
            name,
            value,
        ])
        lines.append(line)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    return out_path
