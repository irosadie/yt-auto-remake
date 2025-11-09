"""
Custom audio visualizer with peak hold indicator bars
"""
import os
import numpy as np
import librosa
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from tqdm import tqdm
import subprocess


def generate_bars_with_peak_hold(
    audio_path: str,
    output_path: str,
    fps: int = 30,
    duration: float = None,
    num_bars: int = 48,
    color: str = '#FFD700',
    peak_color: str = '#FF4444',
    bg_color: str = 'transparent',
    width: int = 1920,
    height: int = 1080
):
    """
    Generate frequency bars visualization with peak hold indicators
    Bars will be positioned at bottom 15% with padding from sides
    
    Args:
        audio_path: Path to audio file
        output_path: Path to output video
        fps: Frames per second
        duration: Duration in seconds (None = full audio)
        num_bars: Number of frequency bars (default 48 for better resolution)
        color: Main bar color (hex)
        peak_color: Peak indicator color (hex)
        bg_color: Background color (hex or 'transparent')
        width: Video width (default 1920)
        height: Video height (default 1080)
    """
    print("Loading audio...")
    y, sr = librosa.load(audio_path, sr=22050, duration=duration)
    
    # Calculate STFT for frequency analysis with better resolution
    hop_length = int(sr / fps)
    n_fft = 4096  # Higher FFT for better frequency resolution
    
    print("Computing spectrogram...")
    D = librosa.stft(y, n_fft=n_fft, hop_length=hop_length)
    magnitude = np.abs(D)
    
    # Use mel scale for better perceptual frequency distribution
    mel_basis = librosa.filters.mel(sr=sr, n_fft=n_fft, n_mels=num_bars, fmin=20, fmax=8000)
    mel_magnitude = np.dot(mel_basis, magnitude)
    
    # Prepare data for each frame
    num_frames = mel_magnitude.shape[1]
    bar_heights = mel_magnitude.T  # Transpose to (frames, bars)
    
    # Normalize to 0-1 range per frequency band for consistent bars
    max_per_band = np.max(bar_heights, axis=0, keepdims=True)
    max_per_band[max_per_band == 0] = 1  # Avoid division by zero
    bar_heights = bar_heights / max_per_band
    
    # Apply power curve for better visual dynamics
    bar_heights = np.power(bar_heights, 0.5)  # Square root for smoother movement
    
    # Smooth bars temporally for less jittery movement
    from scipy.ndimage import gaussian_filter1d
    bar_heights = gaussian_filter1d(bar_heights, sigma=1.5, axis=0)
    
    # Peak hold tracking
    peak_heights = np.zeros(num_bars)
    peak_decay_rate = 0.03  # Slower decay for smoother fall
    
    print(f"Generating {num_frames} frames...")
    
    # Calculate dimensions with padding
    # Horizontal padding: 10% from each side
    h_padding_percent = 0.10
    # Bottom position: 7.5% from bottom (reduced from 15%)
    bottom_padding_percent = 0.095
    # Height of bars area: 16.7% of video height (2/3 of original 25%)
    bars_height_percent = 0.167
    
    # Calculate actual pixels
    h_padding_px = int(width * h_padding_percent)
    bars_width_px = width - (2 * h_padding_px)
    bars_height_px = int(height * bars_height_percent)
    bottom_padding_px = int(height * bottom_padding_percent)
    
    # Setup figure with transparent background for overlay
    is_transparent = bg_color == 'transparent'
    fig_bg = 'none' if is_transparent else bg_color
    
    # Create figure with full video dimensions
    dpi = 100
    fig, ax = plt.subplots(figsize=(width/dpi, height/dpi), dpi=dpi, facecolor=fig_bg)
    if is_transparent:
        fig.patch.set_alpha(0.0)
        ax.set_facecolor('none')
    else:
        ax.set_facecolor(bg_color)
    
    # Set axis limits to match video dimensions
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis('off')
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    
    # Generate frames
    temp_dir = "/tmp/autovideo_bars"
    os.makedirs(temp_dir, exist_ok=True)
    
    for frame_idx in tqdm(range(num_frames), desc="Rendering frames"):
        ax.clear()
        ax.set_xlim(0, width)
        ax.set_ylim(0, height)
        
        if is_transparent:
            ax.set_facecolor('none')
        else:
            ax.set_facecolor(bg_color)
        ax.axis('off')
        
        current_bars = bar_heights[frame_idx]
        
        # Update peak heights
        for i in range(num_bars):
            if current_bars[i] > peak_heights[i]:
                peak_heights[i] = current_bars[i]
            else:
                peak_heights[i] = max(0, peak_heights[i] - peak_decay_rate)
        
        # Calculate bar dimensions
        bar_width_px = bars_width_px / num_bars * 0.8  # 80% width for spacing
        bar_spacing = bars_width_px / num_bars
        
        # Draw bars positioned at bottom with padding
        for i in range(num_bars):
            bar_height = current_bars[i] * bars_height_px
            bar_x = h_padding_px + (i * bar_spacing)
            bar_y = bottom_padding_px
            
            # Draw main bar
            if bar_height > 0:
                rect = plt.Rectangle(
                    (bar_x, bar_y),
                    bar_width_px, bar_height,
                    facecolor=color, edgecolor='none', linewidth=0
                )
                ax.add_patch(rect)
            
            # Draw peak hold indicator (block on top of bar)
            if peak_heights[i] > 0.05:
                peak_height_px = peak_heights[i] * bars_height_px
                peak_block_height_px = 4  # 4 pixels thick
                peak_y = bar_y + peak_height_px - peak_block_height_px/2
                
                rect = plt.Rectangle(
                    (bar_x, peak_y),
                    bar_width_px, peak_block_height_px,
                    facecolor=peak_color, edgecolor='none', linewidth=0
                )
                ax.add_patch(rect)
        
        # Save frame with proper transparency
        frame_path = os.path.join(temp_dir, f"frame_{frame_idx:06d}.png")
        plt.savefig(frame_path, facecolor=fig_bg, dpi=100, 
                   bbox_inches='tight', pad_inches=0, 
                   transparent=is_transparent)
    
    plt.close(fig)
    
    # Combine frames into video with ffmpeg using PNG codec to preserve alpha channel
    print("Encoding video with ffmpeg...")
    frame_pattern = os.path.join(temp_dir, "frame_%06d.png")
    
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", frame_pattern,
        "-i", audio_path,
    ]
    
    if duration:
        cmd.extend(["-t", str(duration)])
    
    cmd.extend([
        "-c:v", "png",  # PNG codec preserves alpha channel
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_path
    ])
    
    subprocess.run(cmd, check=True)
    
    # Cleanup
    print("Cleaning up temporary files...")
    for f in os.listdir(temp_dir):
        os.remove(os.path.join(temp_dir, f))
    os.rmdir(temp_dir)
    
    print(f"✓ Bars visualization saved to: {output_path}")
    return output_path
