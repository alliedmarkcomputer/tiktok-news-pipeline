#!/usr/bin/env python3
"""
Video Assembly Module
Combines avatar video, audio, captions, and overlays into final TikTok video.
Uses FFmpeg + Pillow for compositing.
"""

import os
import sys
import json
import math
import shutil
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter


def hex_to_rgb(hex_color: str) -> tuple:
    """Convert hex color to RGB tuple."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def create_gradient_background(width: int, height: int,
                                top_color: str = "#0f0c29",
                                bottom_color: str = "#302b63") -> Image.Image:
    """Create a vertical gradient background image."""
    top = hex_to_rgb(top_color)
    bottom = hex_to_rgb(bottom_color)
    
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    
    for y in range(height):
        ratio = y / height
        r = int(top[0] + (bottom[0] - top[0]) * ratio)
        g = int(top[1] + (bottom[1] - top[1]) * ratio)
        b = int(top[2] + (bottom[2] - top[2]) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    
    return img


def get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Get a font, trying several common paths."""
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "C:/Windows/Fonts/arial.ttf",
    ]
    
    suffix = "Bold" if bold else ""
    
    for path in font_paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    
    # Last resort: default font
    print("  Warning: No system fonts found, using default")
    return ImageFont.load_default()


def create_topic_banner(width: int, topic: str,
                        bg_color: str = "#ff4444",
                        text_color: str = "#ffffff",
                        font_size: int = 32) -> Image.Image:
    """Create a topic banner overlay for the top of the video."""
    height = font_size + 30
    banner = Image.new("RGBA", (width, height), (*hex_to_rgb(bg_color), 230))
    draw = ImageDraw.Draw(banner)
    font = get_font(font_size, bold=True)
    
    # Truncate topic if too long
    max_chars = int(width / (font_size * 0.5))
    display_text = topic[:max_chars] + "..." if len(topic) > max_chars else topic
    display_text = f"🔴 BREAKING: {display_text}"
    
    # Center text
    bbox = draw.textbbox((0, 0), display_text, font=font)
    text_w = bbox[2] - bbox[0]
    x = (width - text_w) // 2
    y = 12
    
    draw.text((x, y), display_text, fill=text_color, font=font)
    
    return banner


def render_caption_frame(width: int, text: str, font_size: int = 52,
                          text_color: str = "#ffffff",
                          bg_color: str = "#000000",
                          bg_opacity: float = 0.7,
                          max_width_ratio: float = 0.85,
                          highlight_word: str = None) -> Image.Image:
    """
    Render a single caption frame with background box.
    
    Returns RGBA image of just the caption area.
    """
    font = get_font(font_size)
    small_font = get_font(font_size)
    
    max_text_width = int(width * max_width_ratio)
    padding = 20
    line_spacing = 10
    
    # Word wrap
    words = text.split()
    lines = []
    current_line = []
    
    test_img = Image.new("RGBA", (1, 1))
    test_draw = ImageDraw.Draw(test_img)
    
    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = test_draw.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] > max_text_width and current_line:
            lines.append(" ".join(current_line))
            current_line = [word]
        else:
            current_line.append(word)
    if current_line:
        lines.append(" ".join(current_line))
    
    # Calculate dimensions
    line_heights = []
    line_widths = []
    for line in lines:
        bbox = test_draw.textbbox((0, 0), line, font=font)
        line_heights.append(bbox[3] - bbox[1])
        line_widths.append(bbox[2] - bbox[0])
    
    if not line_heights:
        return Image.new("RGBA", (width, 1), (0, 0, 0, 0))
    
    total_height = sum(line_heights) + line_spacing * (len(lines) - 1) + padding * 2
    max_line_width = max(line_widths) if line_widths else 0
    box_width = max_line_width + padding * 2
    
    # Create caption image
    caption = Image.new("RGBA", (width, total_height + 20), (0, 0, 0, 0))
    draw = ImageDraw.Draw(caption)
    
    # Draw background box (rounded rectangle)
    bg_rgb = hex_to_rgb(bg_color)
    bg_rgba = (*bg_rgb, int(255 * bg_opacity))
    
    box_x = (width - box_width) // 2
    box_y = 5
    
    # Draw rounded rect background
    radius = 15
    draw.rounded_rectangle(
        [box_x, box_y, box_x + box_width, box_y + total_height],
        radius=radius,
        fill=bg_rgba
    )
    
    # Draw text
    text_rgb = hex_to_rgb(text_color)
    y = box_y + padding
    
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_w = bbox[2] - bbox[0]
        x = (width - line_w) // 2
        
        # Draw text shadow
        draw.text((x + 2, y + 2), line, fill=(0, 0, 0, 180), font=font)
        # Draw main text
        draw.text((x, y), line, fill=(*text_rgb, 255), font=font)
        
        y += line_heights[lines.index(line)] + line_spacing
    
    return caption


def assemble_video(avatar_video: str, audio_path: str, caption_data: dict,
                   output_path: str, topic: str = "",
                   config: dict = None) -> str:
    """
    Assemble the final TikTok video.
    
    Args:
        avatar_video: Path to avatar animation video
        audio_path: Path to voice audio
        caption_data: Caption data with segments and timestamps
        output_path: Output video path
        topic: News topic for banner
        config: Configuration dict
    
    Returns:
        Path to final video
    """
    if config is None:
        config = {}
    
    # Get settings from config
    width = config.get("resolution", [1080, 1920])[0]
    height = config.get("resolution", [1080, 1920])[1]
    fps = config.get("fps", 25)
    bg_color = config.get("background_color", "#1a1a2e")
    gradient = config.get("background_gradient", True)
    grad_top = config.get("gradient_top", "#0f0c29")
    grad_bottom = config.get("gradient_bottom", "#302b63")
    caption_font_size = config.get("caption_font_size", 52)
    caption_color = config.get("caption_color", "#ffffff")
    caption_bg = config.get("caption_bg_color", "#000000")
    caption_bg_opacity = config.get("caption_bg_opacity", 0.7)
    caption_y_pos = config.get("caption_y_position", 0.72)
    caption_max_w = config.get("caption_max_width", 0.85)
    show_banner = config.get("show_topic_banner", True)
    banner_color = config.get("banner_color", "#ff4444")
    avatar_y_offset = config.get("avatar_y_offset", 200)
    bgm_path = config.get("bgm_path", "assets/bgm.mp3")
    bgm_volume = config.get("bgm_volume", 0.08)
    
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    
    # Check for ffmpeg
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required for video assembly. Install with: apt install ffmpeg")
    
    temp_dir = os.path.join(os.path.dirname(output_path), "assembly_frames")
    os.makedirs(temp_dir, exist_ok=True)
    
    print(f"  Video settings: {width}x{height} @ {fps}fps")
    
    # Create background
    if gradient:
        background = create_gradient_background(width, height, grad_top, grad_bottom)
    else:
        background = Image.new("RGB", (width, height), hex_to_rgb(bg_color))
    
    # Create topic banner
    banner = None
    if show_banner and topic:
        banner = create_topic_banner(width, topic, bg_color=banner_color)
    
    # Get avatar frames from video
    print("  Extracting avatar frames...")
    avatar_frames_dir = os.path.join(temp_dir, "avatar_raw")
    os.makedirs(avatar_frames_dir, exist_ok=True)
    
    subprocess.run([
        "ffmpeg", "-y", "-i", avatar_video,
        "-vf", f"scale=500:-1",
        os.path.join(avatar_frames_dir, "frame_%06d.png")
    ], capture_output=True)
    
    avatar_frame_files = sorted([
        f for f in os.listdir(avatar_frames_dir) if f.endswith(".png")
    ])
    total_avatar_frames = len(avatar_frame_files)
    
    if total_avatar_frames == 0:
        print("  Warning: No avatar frames extracted, using static image")
        # Use static avatar as fallback
        avatar_img = config.get("_avatar_image_path", "assets/avatar.png")
        if os.path.exists(avatar_img):
            static_avatar = Image.open(avatar_img).resize((500, 500))
            static_avatar.save(os.path.join(avatar_frames_dir, "frame_000001.png"))
            avatar_frame_files = ["frame_000001.png"]
            total_avatar_frames = 1
    
    # Determine total duration from audio
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
            capture_output=True, text=True
        )
        total_duration = float(result.stdout.strip())
    except Exception:
        import wave
        with wave.open(audio_path) as w:
            total_duration = w.getnframes() / w.getframerate()
    
    total_frames = int(total_duration * fps)
    print(f"  Total frames to render: {total_frames} ({total_duration:.1f}s)")
    
    # Pre-render caption frames for each segment
    caption_y = int(height * caption_y_pos)
    
    # Build caption timeline: for each frame, find active caption
    def get_active_caption(t: float) -> str:
        for seg in caption_data.get("segments", []):
            if seg["start"] <= t <= seg["end"]:
                return seg["text"]
        return ""
    
    # Render composite frames
    # --- Use ffmpeg-based compositing (memory efficient) ---
    print("  Compositing with ffmpeg (memory-efficient mode)...")
    
    # Save background as a single image
    bg_path = os.path.join(temp_dir, "bg.png")
    background.save(bg_path)
    
    # Save banner if exists
    banner_path = None
    if banner:
        banner_path = os.path.join(temp_dir, "banner.png")
        banner.save(banner_path)
    
    # Free PIL objects now — we're done with Python image processing
    del background
    if banner:
        del banner
    
    # Build the ASS subtitle file path
    ass_path = os.path.join(os.path.dirname(audio_path), "captions.ass")
    srt_path = os.path.join(os.path.dirname(audio_path), "captions.srt")
    
    # Build ffmpeg filter graph step by step
    avatar_x = (width - 500) // 2
    avatar_y = avatar_y_offset
    
    inputs = [
        "-loop", "1", "-t", str(total_duration + 1), "-i", bg_path,   # input 0: bg
        "-i", avatar_video,                                              # input 1: avatar
        "-i", audio_path,                                                # input 2: audio
    ]
    input_idx = 3
    
    # Build filter chain
    # Step 1: Scale background to target resolution
    filters = []
    filters.append(f"[0:v]scale={width}:{height},setsar=1[bg]")
    
    # Step 2: Scale avatar
    filters.append(f"[1:v]scale=500:-1[avatar]")
    
    # Step 3: Overlay avatar on background
    filters.append(
        f"[bg][avatar]overlay={avatar_x}:{avatar_y}:shortest=1[composed]"
    )
    
    # Step 4: Overlay banner if present
    current_label = "composed"
    if banner_path:
        inputs.extend(["-i", banner_path])  # input 3: banner
        filters.append(f"[{input_idx}:v]scale={width}:-1[bnr]")
        filters.append(f"[{current_label}][bnr]overlay=0:0[with_banner]")
        current_label = "with_banner"
        input_idx += 1
    
    # Step 5: Burn in subtitles (ASS preferred, SRT fallback)
    # Use the ass/subtitles filter directly on the composed video
    if os.path.exists(ass_path):
        # ass filter uses absolute path — escape special chars for ffmpeg
        escaped_ass = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        filters.append(f"[{current_label}]ass='{escaped_ass}'[vout]")
    elif os.path.exists(srt_path):
        escaped_srt = os.path.abspath(srt_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        margin_v = int(height * 0.22)
        force_style = (
            f"FontSize={caption_font_size},"
            f"PrimaryColour=&Hffffff&,"
            f"BackColour=&H80000000&,"
            f"BorderStyle=4,Outline=0,Shadow=0,"
            f"MarginV={margin_v}"
        )
        filters.append(
            f"[{current_label}]subtitles='{escaped_srt}':force_style='{force_style}'[vout]"
        )
    else:
        # No subtitles available — just pass through
        filters.append(f"[{current_label}]copy[vout]")
    
    filter_complex = ";".join(filters)
    
    # Compile final video with ffmpeg
    print("  Encoding final video with ffmpeg...")
    
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "2:a",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        output_path
    ]
    
    print(f"  Running: ffmpeg with {len(filters)}-stage filter graph...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"  FFmpeg error (stage 1): {result.stderr[-500:]}")
        
        # Fallback: drop banner + subtitles, just bg + avatar + audio
        print("  Retrying without banner/subtitles...")
        cmd_fallback = [
            "ffmpeg", "-y",
            "-loop", "1", "-t", str(total_duration + 1), "-i", bg_path,
            "-i", avatar_video,
            "-i", audio_path,
            "-filter_complex",
            f"[0:v]scale={width}:{height},setsar=1[bg];"
            f"[1:v]scale=500:-1[av];"
            f"[bg][av]overlay={avatar_x}:{avatar_y}:shortest=1,"
            f"format=yuv420p[vout]",
            "-map", "[vout]",
            "-map", "2:a",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            output_path
        ]
        result = subprocess.run(cmd_fallback, capture_output=True, text=True)
        
        if result.returncode != 0:
            print(f"  FFmpeg error (stage 2): {result.stderr[-500:]}")
            
            # Ultimate fallback: color source + avatar, no image inputs
            print("  Retrying with color source (no image loop)...")
            bg_hex = bg_color.lstrip("#")
            cmd_simple = [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i",
                f"color=c=0x{bg_hex}:s={width}x{height}:d={total_duration}:r={fps}",
                "-i", avatar_video,
                "-i", audio_path,
                "-filter_complex",
                f"[1:v]scale=500:-1[av];"
                f"[0:v][av]overlay=(W-w)/2:{avatar_y}:shortest=1,"
                f"format=yuv420p[vout]",
                "-map", "[vout]",
                "-map", "2:a",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-shortest",
                output_path
            ]
            result = subprocess.run(cmd_simple, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg failed all attempts: {result.stderr[-300:]}")
    
    # Clean up temp frames
    shutil.rmtree(temp_dir, ignore_errors=True)
    
    # Get final file size
    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"  Final video: {output_path} ({size_mb:.1f} MB)")
    
    return output_path


# --- Standalone usage ---
if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python assemble_video.py <avatar_video> <audio> <captions_json> [output]")
        print("   eg: python assemble_video.py temp/avatar.mp4 temp/voice.wav temp/captions.json")
        sys.exit(1)
    
    avatar = sys.argv[1]
    audio = sys.argv[2]
    captions_path = sys.argv[3]
    output = sys.argv[4] if len(sys.argv) > 4 else "output/final_video.mp4"
    
    with open(captions_path) as f:
        captions = json.load(f)
    
    result = assemble_video(avatar, audio, captions, output, topic="Breaking News")
    print(f"\nFinal video: {result}")
