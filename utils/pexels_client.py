import math
import os
import pathlib
import random
import subprocess
from typing import Dict, List, Tuple, Optional

import requests
from tqdm import tqdm

PEXELS_ENDPOINT = "https://api.pexels.com/videos/search"

# Load spaCy model (lazy loading)
_nlp = None

def _get_nlp():
    """Lazy load spaCy model. Tries medium model first (has vectors), then falls back to small."""
    global _nlp
    if _nlp is None:
        try:
            import spacy
            # Try medium model first (has word vectors for similarity)
            try:
                _nlp = spacy.load("en_core_web_md")
                print("   🧠 Using spaCy en_core_web_md for intelligent keyword generation")
            except:
                # Fall back to small model (no vectors, but still works for basic POS)
                _nlp = spacy.load("en_core_web_sm")
                print("   🧠 Using spaCy en_core_web_sm (limited similarity features)")
        except Exception as e:
            print(f"   ⚠ Warning: Could not load spaCy model ({e}). Using fallback keyword generation.")
            _nlp = False  # Mark as failed to avoid retrying
    return _nlp


def generate_alternative_keywords(original_keywords: str) -> List[str]:
    """
    Generate alternative/related keywords from the original query using spaCy for semantic similarity.
    Falls back to hardcoded synonyms if spaCy is not available.
    """
    words = original_keywords.lower().split()
    alternatives = []
    
    # Add original
    alternatives.append(original_keywords)
    
    # Try using spaCy for intelligent synonym generation
    nlp = _get_nlp()
    if nlp and nlp is not False:
        try:
            # Process each word to find similar words
            for word in words:
                doc = nlp(word)
                if doc and len(doc) > 0:
                    token = doc[0]
                    # Get similar words based on vector similarity
                    similar_words = []
                    
                    # Query spaCy vocab for similar words
                    if token.has_vector:
                        queries = [
                            nlp(w) for w in [
                                'travel', 'journey', 'adventure', 'explore', 'wanderer', 'vacation',
                                'walk', 'hiking', 'trekking', 'stroll', 'path', 'trek',
                                'alone', 'solo', 'solitary', 'peaceful', 'quiet', 'serene',
                                'mountain', 'peak', 'alpine', 'hillside', 'summit', 'landscape',
                                'forest', 'woods', 'woodland', 'trees', 'jungle', 'nature',
                                'sea', 'ocean', 'beach', 'coast', 'water', 'waves',
                                'city', 'urban', 'street', 'downtown', 'metropolitan',
                                'sky', 'clouds', 'sunset', 'sunrise', 'aerial', 'horizon',
                                'night', 'evening', 'dark', 'lights', 'dusk',
                                'road', 'highway', 'route', 'street', 'path'
                            ]
                        ]
                        
                        # Calculate similarity and get top matches
                        similarities = [(q[0].text, token.similarity(q[0])) for q in queries if len(q) > 0 and q[0].has_vector]
                        similarities.sort(key=lambda x: x[1], reverse=True)
                        similar_words = [w for w, sim in similarities[:5] if sim > 0.5]  # Top 5 with similarity > 0.5
                    
                    # Generate variations by replacing the word
                    for similar in similar_words[:3]:  # Top 3 similar words
                        new_phrase = ' '.join([similar if w == word else w for w in words])
                        alternatives.append(new_phrase)
        except Exception as e:
            print(f"   ⚠ spaCy processing error: {e}, using fallback")
            nlp = False  # Disable for future calls
    
    # Fallback to hardcoded synonyms if spaCy failed or not available
    if not nlp or nlp is False:
        keyword_synonyms = {
            'traveller': ['travel', 'journey', 'wanderer', 'explorer', 'adventure', 'vacation'],
            'travel': ['journey', 'trip', 'wanderlust', 'explore', 'vacation'],
            'walk': ['walking', 'hiking', 'stroll', 'trek', 'path'],
            'alone': ['solo', 'solitude', 'peaceful', 'quiet', 'serene'],
            'mountain': ['mountains', 'peak', 'alpine', 'landscape', 'nature', 'hillside'],
            'forest': ['woods', 'trees', 'woodland', 'nature', 'jungle'],
            'sea': ['ocean', 'beach', 'coast', 'waves', 'water'],
            'city': ['urban', 'street', 'cityscape', 'downtown', 'metropolitan'],
            'sky': ['clouds', 'sunset', 'sunrise', 'aerial', 'horizon'],
            'night': ['evening', 'dark', 'lights', 'nighttime', 'dusk'],
            'road': ['highway', 'path', 'street', 'route', 'journey'],
        }
        
        # Generate combinations with synonyms
        for word in words:
            if word in keyword_synonyms:
                for synonym in keyword_synonyms[word][:3]:  # Take top 3 synonyms
                    new_phrase = ' '.join([synonym if w == word else w for w in words])
                    alternatives.append(new_phrase)
        
        # Add broader single keywords
        for word in words:
            if word in keyword_synonyms:
                alternatives.extend(keyword_synonyms[word][:2])
    
    # Add generic fallbacks
    alternatives.extend([
        'nature landscape',
        'scenic view',
        'beautiful scenery',
        'cinematic nature',
        'peaceful nature'
    ])
    
    # Remove duplicates while preserving order
    seen = set()
    unique_alternatives = []
    for alt in alternatives:
        if alt not in seen:
            seen.add(alt)
            unique_alternatives.append(alt)
    
    return unique_alternatives


def search_videos(api_key: str, query: str, per_page: int = 15, max_pages: int = 2) -> List[Dict]:
    """
    Search Pexels for videos and return raw items. Set a cap via max_pages to limit results.
    ONLY returns landscape 16:9 videos.
    """
    headers = {"Authorization": api_key}
    out: List[Dict] = []
    target_aspect = 16.0 / 9.0
    aspect_tolerance = 0.05
    
    for page in range(1, max_pages + 1):
        params = {
            "query": query, 
            "per_page": per_page, 
            "page": page,
            "orientation": "landscape"  # Force landscape only
        }
        resp = requests.get(PEXELS_ENDPOINT, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        vids = data.get("videos", [])
        if not vids:
            break
        
        # Filter only 16:9 videos
        for vid in vids:
            w = vid.get("width", 0)
            h = vid.get("height", 0)
            if w > 0 and h > 0:
                aspect = w / h
                if abs(aspect - target_aspect) <= aspect_tolerance:
                    out.append(vid)
        
        # Stop early if result count smaller than per_page
        if len(vids) < per_page:
            break
    return out


def search_videos_with_fallback(
    api_key: str, 
    original_keywords: str, 
    target_duration: float,
    per_page: int = 15, 
    max_pages: int = 3
) -> List[Dict]:
    """
    Search Pexels videos with intelligent fallback to alternative keywords.
    Continues searching until we have enough video duration to cover target (with buffer).
    """
    all_videos = []
    total_duration = 0.0
    target_with_buffer = target_duration * 1.5  # 50% buffer
    
    # Generate alternative keywords
    alternative_keywords = generate_alternative_keywords(original_keywords)
    
    print(f"   🔍 Searching with primary keywords: '{original_keywords}'")
    
    # Try each keyword until we have enough videos
    for idx, keywords in enumerate(alternative_keywords):
        if total_duration >= target_with_buffer:
            break
        
        try:
            if idx > 0:
                print(f"   🔄 Trying alternative keywords: '{keywords}'")
            
            videos = search_videos(api_key, keywords, per_page, max_pages)
            
            if videos:
                # Filter out duplicates based on video ID
                existing_ids = {v.get('id') for v in all_videos}
                new_videos = [v for v in videos if v.get('id') not in existing_ids]
                
                if new_videos:
                    all_videos.extend(new_videos)
                    # Calculate total available duration
                    total_duration = sum(float(v.get("duration", 0)) for v in all_videos)
                    print(f"   ✓ Found {len(new_videos)} new video(s), total: {len(all_videos)} videos ({total_duration:.1f}s duration)")
                
        except Exception as e:
            print(f"   ⚠ Error searching '{keywords}': {e}")
            continue
        
        # Limit search attempts to avoid excessive API calls
        if idx >= 5:  # Stop after trying 6 keyword variations (0-5)
            break
    
    if total_duration < target_duration:
        print(f"   ⚠ Warning: Found videos ({total_duration:.1f}s) may not fully cover target duration ({target_duration:.1f}s)")
        print(f"   💡 Videos will be repeated to fill the gap")
    
    return all_videos


def _pick_file_for_resolution(video_files: List[Dict], target_w: int, target_h: int) -> Dict:
    """Pick the best file for the target resolution (closest width >= target else largest).
    Prioritize 16:9 aspect ratio files."""
    if not video_files:
        return {}
    
    target_aspect = 16.0 / 9.0
    
    # Filter files that are 16:9 (with tolerance)
    aspect_tolerance = 0.05
    widescreen_files = []
    for f in video_files:
        w = f.get("width", 0)
        h = f.get("height", 0)
        if w > 0 and h > 0:
            aspect = w / h
            if abs(aspect - target_aspect) <= aspect_tolerance:
                widescreen_files.append(f)
    
    # If we have 16:9 files, pick from those
    files_to_consider = widescreen_files if widescreen_files else video_files
    
    # Prefer files >= target width; else fall back to the largest width
    sorted_files = sorted(files_to_consider, key=lambda f: (f.get("width", 0), f.get("height", 0)))
    candidates = [f for f in sorted_files if f.get("width", 0) >= target_w]
    return (candidates[0] if candidates else sorted_files[-1])


def plan_video_downloads(
    items: List[Dict],
    target_duration: float,
    target_w: int,
    target_h: int,
    max_clips: Optional[int] = None,
) -> List[Tuple[str, float]]:
    """
    From Pexels items, select enough video file URLs to cover target_duration.
    Returns a list of (url, duration).
    
    If max_clips is None, auto-calculate needed clips with 1.5x buffer.
    Randomly shuffles items after each complete cycle ONLY if clips need to be repeated.
    """
    picks: List[Tuple[str, float]] = []
    total = 0.0
    i = 0
    working_items = items.copy()
    
    # Auto-calculate max_clips if not specified (with 1.5x buffer for safety)
    if max_clips is None:
        if working_items:
            # Calculate average duration of available videos
            avg_duration = sum(float(item.get("duration", 10.0)) for item in working_items) / len(working_items)
            # Estimate needed clips with 1.5x buffer (50% extra for transitions and safety)
            estimated_clips = math.ceil((target_duration / avg_duration) * 1.5)
            max_clips = max(estimated_clips, len(working_items) * 2)  # At least allow 2 cycles
            print(f"   📊 Auto-calculated max_clips: {max_clips} (avg video duration: {avg_duration:.1f}s)")
        else:
            max_clips = 50  # Fallback default
    
    # Loop through items repeatedly if needed (avoid infinite loop with cap)
    while total < target_duration and len(picks) < max_clips and working_items:
        # Re-shuffle ONLY when we need to repeat (after first complete cycle)
        if i > 0 and i % len(working_items) == 0:
            random.shuffle(working_items)
        
        item = working_items[i % len(working_items)]
        file = _pick_file_for_resolution(item.get("video_files", []), target_w, target_h)
        if file:
            url = file.get("link")
            dur = float(item.get("duration", 0.0))
            if url and dur > 0:
                picks.append((url, dur))
                total += dur
        i += 1
        if i > len(working_items) * 20:  # safety to prevent runaway loops
            break
    
    return picks


sesson_bug = None  # placeholder to keep context unique
session = requests.Session()

def _validate_video(video_path: str) -> bool:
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
        
    except Exception as e:
        print(f"   ⚠️  Validation error: {e}")
        return False

def _download_single_video(args):
    """Helper function to download a single video (for parallel execution)."""
    idx, url, dur, out_dir = args
    fname = pathlib.Path(out_dir) / f"pexels_{idx:03d}.mp4"
    
    # Skip if already exists and is valid
    if fname.exists() and fname.stat().st_size > 0:
        # Validate existing file
        if _validate_video(str(fname)):
            return (str(fname), dur, idx, True)  # True = skipped
        else:
            print(f"   ⚠️  Clip {idx} is corrupt, re-downloading...")
            fname.unlink()
    
    # Retry up to 3 times on failure
    for attempt in range(3):
        try:
            with session.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length", 0))
                with open(fname, "wb") as f, tqdm(
                    total=total, unit="B", unit_scale=True, desc=f"Clip {idx}", position=idx-1, leave=False) as pbar:
                    for chunk in r.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                            pbar.update(len(chunk))
            
            # Validate downloaded video
            if not _validate_video(str(fname)):
                print(f"   ⚠️  Downloaded clip {idx} is corrupt, retrying... (attempt {attempt + 1}/3)")
                if fname.exists():
                    fname.unlink()
                if attempt < 2:
                    continue
                else:
                    raise Exception(f"Downloaded corrupt video after 3 attempts")
            
            return (str(fname), dur, idx, False)  # False = downloaded
        except Exception as e:
            if attempt < 2:
                if fname.exists():
                    fname.unlink()
            else:
                raise Exception(f"Failed to download clip {idx} after 3 attempts: {e}")
    
    return (str(fname), dur, idx, False)


def download_videos(urls_with_duration: List[Tuple[str, float]], out_dir: str) -> List[Tuple[str, float]]:
    """Download the URLs to out_dir with parallel downloads; return list of (local_path, duration).
    Skips download if file already exists. Uses ThreadPoolExecutor for parallel downloads.
    Filters out corrupt videos automatically."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import multiprocessing
    
    os.makedirs(out_dir, exist_ok=True)
    
    # Prepare download tasks
    tasks = [(idx, url, dur, out_dir) for idx, (url, dur) in enumerate(urls_with_duration, start=1)]
    
    # Use 4 parallel downloads (good balance between speed and server load)
    max_workers = min(4, multiprocessing.cpu_count())
    print(f"   🚀 Downloading {len(tasks)} clips with {max_workers} parallel workers...")
    
    results = {}
    skipped = 0
    downloaded = 0
    failed = 0
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_download_single_video, task): task for task in tasks}
        
        for future in as_completed(futures):
            try:
                fname, dur, idx, was_skipped = future.result()
                results[idx] = (fname, dur)
                if was_skipped:
                    skipped += 1
                    print(f"   ⏩ Skipping clip {idx} (already exists)")
                else:
                    downloaded += 1
            except Exception as e:
                failed += 1
                print(f"   ✗ Error downloading clip: {e}")
    
    # Return in original order, filtering out failed downloads
    ordered_results = [results[idx] for idx in sorted(results.keys())]
    
    if failed > 0:
        print(f"   ⚠️  {failed} clip(s) failed to download or were corrupt")
    print(f"   ✓ Downloaded {downloaded} new clips, skipped {skipped} existing clips")
    
    return ordered_results
