#!/usr/bin/env python3
"""
Avatar Animation Module
Generates a talking head video from a static image + audio.
Primary: SadTalker (requires setup)
Fallback: Simple animated avatar with breathing/pulsing effect
"""

import os
import sys
import math
import wave
import json
import subprocess
import shutil


def get_audio_duration(audio_path: str) -> float:
    """Get duration of audio file in seconds."""
    try:
        with wave.open(audio_path) as w:
            return w.getnframes() / w.getframerate()
    except Exception:
        # Try ffprobe
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
                capture_output=True, text=True
            )
            return float(result.stdout.strip())
        except Exception:
            # Rough estimate from file size for mp3
            size = os.path.getsize(audio_path)
            return size / 16000  # very rough estimate


def generate_avatar_sadtalker(image_path: str, audio_path: str,
                               output_path: str) -> bool:
    """
    Generate talking head using SadTalker.
    Requires SadTalker to be installed.
    
    Returns True if successful.
    """
    sadtalker_dir = os.path.expanduser("~/SadTalker")
    
    if not os.path.exists(sadtalker_dir):
        print("  SadTalker not found at ~/SadTalker")
        print("  To install: see README.md for SadTalker setup instructions")
        return False
    
    try:
        print("  Running SadTalker...")
        result = subprocess.run([
            "python", os.path.join(sadtalker_dir, "inference.py"),
            "--driven_audio", os.path.abspath(audio_path),
            "--source_image", os.path.abspath(image_path),
            "--result_dir", os.path.dirname(os.path.abspath(output_path)),
            "--still",
            "--preprocess", "crop",
            "--enhancer", "gfpgan",
        ], capture_output=True, text=True, cwd=sadtalker_dir)
        
        if result.returncode != 0:
            print(f"  SadTalker error: {result.stderr[:200]}")
            return False
        
        # Find the output file SadTalker created
        result_dir = os.path.dirname(os.path.abspath(output_path))
        for f in os.listdir(result_dir):
            if f.endswith(".mp4") and "sadtalker" in f.lower():
                shutil.move(os.path.join(result_dir, f), output_path)
                print(f"  SadTalker output: {output_path}")
                return True
        
        return False
        
    except Exception as e:
        print(f"  SadTalker failed: {e}")
        return False


def generate_avatar_simple(image_path: str, audio_path: str, output_path: str,
                           fps: int = 25) -> bool:
    """
    Generate a simple animated avatar with subtle motion effects.
    Uses PIL for ONE static asset prep, then ffmpeg filters for all animation.
    
    Memory-efficient: no frame-by-frame rendering. All animation is done via
    ffmpeg filter expressions (zoompan + overlay offset math).
    
    Effects:
    - Gentle breathing scale animation
    - Subtle left-right head sway
    - Speaking pulse effect
    - Soft glow behind avatar
    """
    try:
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        print("  Error: Pillow required for avatar prep")
        return False
    
    if not shutil.which("ffmpeg"):
        print("  Error: ffmpeg required for avatar animation")
        return False
    
    print("  Generating animated avatar (ffmpeg filter mode)...")
    
    duration = get_audio_duration(audio_path)
    
    # --- Step 1: Prepare static assets with PIL (one-time, low memory) ---
    avatar_size = 500
    frame_w, frame_h = 600, 600
    
    # Load and resize avatar
    avatar = Image.open(image_path).convert("RGBA")
    avatar = avatar.resize((avatar_size, avatar_size), Image.LANCZOS)
    
    # Create circular mask
    mask = Image.new("L", (avatar_size, avatar_size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([10, 10, avatar_size - 10, avatar_size - 10], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(3))
    
    # Apply circular mask
    circular_avatar = Image.new("RGBA", (avatar_size, avatar_size), (0, 0, 0, 0))
    circular_avatar.paste(avatar, (0, 0), mask)
    
    # Create glow layer (static — ffmpeg will handle the pulse via opacity)
    glow = Image.new("RGBA", (frame_w, frame_h), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_radius = avatar_size // 2 + 20
    cx, cy = frame_w // 2, frame_h // 2
    glow_draw.ellipse(
        [cx - glow_radius, cy - glow_radius,
         cx + glow_radius, cy + glow_radius],
        fill=(100, 100, 255, 50)
    )
    glow = glow.filter(ImageFilter.GaussianBlur(20))
    
    # Composite: glow + avatar centered on a transparent frame
    static_frame = Image.new("RGBA", (frame_w, frame_h), (0, 0, 0, 0))
    static_frame = Image.alpha_composite(static_frame, glow)
    avatar_x = (frame_w - avatar_size) // 2
    avatar_y = (frame_h - avatar_size) // 2
    static_frame.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)
    
    # Save the single static asset
    temp_dir = os.path.dirname(output_path)
    static_path = os.path.join(temp_dir, "avatar_static.png")
    static_frame.save(static_path, "PNG")
    
    # Free PIL memory immediately
    del avatar, mask, circular_avatar, glow, static_frame
    
    print(f"  Static avatar asset prepared: {static_path}")
    print(f"  Animating {duration:.1f}s with ffmpeg filters...")
    
    # --- Step 2: Use ffmpeg filters for all animation ---
    # zoompan handles breathing/speaking scale + position sway
    # All math done in ffmpeg expressions — zero Python memory usage
    #
    # Expression variables:
    #   on = output frame number, time = on/fps
    #   Breathing: sin(2*PI*time/3.5) * 0.015
    #   Speaking:  abs(sin(2*PI*time*4)) * 0.008
    #   Sway X:   sin(2*PI*time/5.0) * 4
    #   Sway Y:   sin(2*PI*time/3.5) * 3
    
    # zoompan: zoom controls scale, x/y control position
    # zoom = 1 + breathing + speaking
    # We use a slightly oversized source so zoom works (zoompan zooms into the image)
    zoom_expr = (
        "1.0"
        "+sin(2*PI*(on/{fps})/3.5)*0.015"
        "+abs(sin(2*PI*(on/{fps})*4))*0.008"
    ).format(fps=fps)
    
    # x/y offset from center (zoompan coords are top-left of the crop window)
    # Base center: (iw - iw/zoom)/2, adjusted by sway
    x_expr = (
        "(iw-iw/zoom)/2 - sin(2*PI*(on/{fps})/5.0)*4"
    ).format(fps=fps)
    
    y_expr = (
        "(ih-ih/zoom)/2 - sin(2*PI*(on/{fps})/3.5)*3"
    ).format(fps=fps)
    
    total_frames = int(duration * fps) + fps  # +1s buffer
    
    filter_complex = (
        f"[0:v]zoompan=z='{zoom_expr}':"
        f"x='{x_expr}':"
        f"y='{y_expr}':"
        f"d={total_frames}:s={frame_w}x{frame_h}:fps={fps},"
        f"format=yuv420p[vout]"
    )
    
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", static_path,         # input 0: static avatar image
        "-i", audio_path,          # input 1: audio
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "1:a",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-t", str(duration + 0.5),
        output_path
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"  FFmpeg zoompan failed: {result.stderr[-400:]}")
        print("  Falling back to simple loop approach...")
        
        # Simpler fallback: just loop the static image as video
        cmd_simple = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", static_path,
            "-i", audio_path,
            "-vf", f"scale={frame_w}:{frame_h},format=yuv420p",
            "-c:v", "libx264",
            "-preset", "fast",
            "-c:a", "aac",
            "-shortest",
            "-t", str(duration + 0.5),
            output_path
        ]
        result = subprocess.run(cmd_simple, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  Simple fallback also failed: {result.stderr[-300:]}")
            return False
    
    # Clean up static asset
    try:
        os.remove(static_path)
    except OSError:
        pass
    
    print(f"  Avatar video saved: {output_path}")
    return True


def generate_avatar(image_path: str, audio_path: str, output_path: str,
                    engine: str = "auto", fps: int = 25) -> str:
    """
    Generate animated avatar video.
    
    Args:
        image_path: Path to avatar image
        audio_path: Path to audio file
        output_path: Output video path
        engine: "sadtalker", "simple", or "auto"
        fps: Frames per second
    
    Returns:
        Path to generated video
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Avatar image not found: {image_path}")
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    
    success = False
    
    # Try SadTalker first
    if engine in ("sadtalker", "auto"):
        success = generate_avatar_sadtalker(image_path, audio_path, output_path)
    
    # Fall back to simple animation
    if not success and engine in ("simple", "auto"):
        success = generate_avatar_simple(image_path, audio_path, output_path, fps=fps)
    
    if not success:
        raise RuntimeError("All avatar generation methods failed!")
    
    return output_path


# --- Standalone usage ---
if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python generate_avatar.py <image_path> <audio_path> [output_path]")
        print("   eg: python generate_avatar.py assets/avatar.png temp/voice.wav temp/avatar.mp4")
        sys.exit(1)
    
    image = sys.argv[1]
    audio = sys.argv[2]
    output = sys.argv[3] if len(sys.argv) > 3 else "temp/avatar.mp4"
    
    result = generate_avatar(image, audio, output)
    print(f"\nAvatar video generated: {result}")
