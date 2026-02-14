#!/usr/bin/env python3
"""
TikTok News Video Pipeline - Main Orchestrator
================================================
Generates a complete vertical TikTok video from a news topic.

Usage:
    python generate.py "Federal Reserve raises interest rates by 0.25%"
    python generate.py "Tesla stock crashes 15% after earnings miss" --duration 45
    python generate.py "Bitcoin hits new all-time high" --engine edge --no-banner
"""

import argparse
import os
import sys
import time
import json
import wave
import shutil
import yaml
from datetime import datetime


def load_config(config_path: str = "config.yaml") -> dict:
    """Load configuration from YAML file."""
    if not os.path.exists(config_path):
        print(f"Warning: Config file not found at {config_path}, using defaults")
        return {}
    
    with open(config_path) as f:
        config = yaml.safe_load(f)
    
    # Resolve environment variables in string values
    def resolve_env(value):
        if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
            env_var = value[2:-1]
            return os.environ.get(env_var, value)
        return value
    
    for key, value in config.items():
        config[key] = resolve_env(value)
    
    return config


def get_audio_duration(audio_path: str) -> float:
    """Get audio file duration in seconds."""
    try:
        with wave.open(audio_path) as w:
            return w.getnframes() / w.getframerate()
    except Exception:
        try:
            import subprocess
            result = subprocess.run(
                ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
                capture_output=True, text=True
            )
            return float(result.stdout.strip())
        except Exception:
            return 60.0  # fallback estimate


def main():
    parser = argparse.ArgumentParser(
        description="Generate TikTok news videos from a topic",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python generate.py "Federal Reserve raises interest rates"
  python generate.py "Bitcoin hits 100k" --duration 45
  python generate.py "AI replaces all jobs" --engine edge --style news_finance
        """
    )
    parser.add_argument("topic", help="News topic to create a video about")
    parser.add_argument("--config", default="config.yaml", help="Config file path")
    parser.add_argument("--duration", type=int, default=None, help="Target duration (seconds)")
    parser.add_argument("--engine", choices=["auto", "chatterbox", "edge"],
                        default=None, help="TTS engine to use")
    parser.add_argument("--avatar-engine", choices=["auto", "sadtalker", "simple"],
                        default=None, help="Avatar animation engine")
    parser.add_argument("--no-banner", action="store_true", help="Disable topic banner")
    parser.add_argument("--style", default=None, help="Script style override")
    parser.add_argument("--output", default=None, help="Output file path")
    parser.add_argument("--skip-script", action="store_true",
                        help="Skip script generation (use existing temp/script.json)")
    parser.add_argument("--skip-voice", action="store_true",
                        help="Skip voice generation (use existing temp/voice.wav)")
    parser.add_argument("--skip-avatar", action="store_true",
                        help="Skip avatar generation (use existing temp/avatar.mp4)")
    parser.add_argument("--skip-captions", action="store_true",
                        help="Skip caption generation (use existing temp/captions.json)")
    
    args = parser.parse_args()
    
    # Change to pipeline directory
    pipeline_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(pipeline_dir)
    
    # Load config
    config = load_config(args.config)
    
    # Override config with CLI args
    if args.duration:
        config["max_duration_seconds"] = args.duration
    if args.engine:
        config["tts_engine"] = args.engine
    if args.avatar_engine:
        config["avatar_engine"] = args.avatar_engine
    if args.no_banner:
        config["show_topic_banner"] = False
    
    # Settings
    topic = args.topic
    max_duration = config.get("max_duration_seconds", 60)
    target_wpm = config.get("target_wpm", 170)
    tts_engine = config.get("tts_engine", "auto")
    edge_voice = config.get("edge_tts_voice", "en-US-GuyNeural")
    avatar_engine = config.get("avatar_engine", "auto")
    avatar_image = config.get("avatar_image", "assets/avatar.png")
    voice_sample = config.get("voice_sample", "assets/voice_sample.wav")
    output_dir = config.get("output_dir", "output")
    temp_dir = config.get("temp_dir", "temp")
    fps = config.get("fps", 25)
    resolution = tuple(config.get("resolution", [1080, 1920]))
    caption_font_size = config.get("caption_font_size", 52)
    
    # Create directories
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)
    
    # Generate output filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c if c.isalnum() or c in " -_" else "" for c in topic)[:40]
    safe_topic = safe_topic.strip().replace(" ", "_")
    
    if args.output:
        output_path = args.output
    else:
        output_path = os.path.join(output_dir, f"{timestamp}_{safe_topic}.mp4")
    
    # ===== PIPELINE START =====
    print("\n" + "=" * 60)
    print("🎬 TikTok News Video Pipeline")
    print("=" * 60)
    print(f"📰 Topic: {topic}")
    print(f"⏱  Target duration: {max_duration}s")
    print(f"🎙  TTS engine: {tts_engine}")
    print(f"📐 Resolution: {resolution[0]}x{resolution[1]}")
    print(f"📁 Output: {output_path}")
    print("=" * 60)
    
    start_time = time.time()
    
    # --- Stage 1: Script Generation ---
    script_path = os.path.join(temp_dir, "script.json")
    
    if args.skip_script and os.path.exists(script_path):
        print("\n⏭  Skipping script generation (using existing)")
        with open(script_path) as f:
            script_data = json.load(f)
    else:
        print("\n📝 Stage 1/5: Generating script...")
        stage_start = time.time()
        
        from scripts.generate_script import generate_script, save_script
        
        api_key = config.get("anthropic_api_key")
        if api_key and api_key.startswith("${"):
            api_key = None  # env var not resolved
        
        script_data = generate_script(
            topic=topic,
            max_duration=max_duration,
            target_wpm=target_wpm,
            api_key=api_key
        )
        save_script(script_data, script_path)
        
        print(f"  ✅ Script generated in {time.time() - stage_start:.1f}s")
    
    # --- Stage 2: Voice Synthesis ---
    voice_path = os.path.join(temp_dir, "voice.wav")
    
    if args.skip_voice and os.path.exists(voice_path):
        print("\n⏭  Skipping voice generation (using existing)")
    else:
        print("\n🎙  Stage 2/5: Synthesizing voice...")
        stage_start = time.time()
        
        from scripts.generate_voice import generate_voice
        
        full_script = script_data["full_script"]
        sample = voice_sample if os.path.exists(voice_sample) else None
        
        voice_path = generate_voice(
            text=full_script,
            output_path=voice_path,
            voice_sample=sample,
            engine=tts_engine,
            edge_voice=edge_voice
        )
        
        print(f"  ✅ Voice synthesized in {time.time() - stage_start:.1f}s")
    
    # Get audio duration
    audio_duration = get_audio_duration(voice_path)
    print(f"  📊 Audio duration: {audio_duration:.1f}s")
    
    # --- Stage 3: Avatar Animation ---
    avatar_path = os.path.join(temp_dir, "avatar.mp4")
    
    if args.skip_avatar and os.path.exists(avatar_path):
        print("\n⏭  Skipping avatar generation (using existing)")
    else:
        print("\n🤖 Stage 3/5: Generating avatar animation...")
        stage_start = time.time()
        
        from scripts.generate_avatar import generate_avatar
        
        if not os.path.exists(avatar_image):
            print(f"  Warning: Avatar image not found at {avatar_image}")
            print("  Generating placeholder avatar...")
            _create_placeholder_avatar(avatar_image)
        
        config["_avatar_image_path"] = avatar_image
        
        generate_avatar(
            image_path=avatar_image,
            audio_path=voice_path,
            output_path=avatar_path,
            engine=avatar_engine,
            fps=fps
        )
        
        print(f"  ✅ Avatar animated in {time.time() - stage_start:.1f}s")
    
    # --- Stage 4: Caption Generation ---
    captions_json = os.path.join(temp_dir, "captions.json")
    
    if args.skip_captions and os.path.exists(captions_json):
        print("\n⏭  Skipping caption generation (using existing)")
        with open(captions_json) as f:
            caption_data = json.load(f)
    else:
        print("\n💬 Stage 4/5: Generating captions...")
        stage_start = time.time()
        
        from scripts.generate_captions import generate_captions
        
        caption_data = generate_captions(
            audio_path=voice_path,
            output_dir=temp_dir,
            script_data=script_data,
            audio_duration=audio_duration,
            resolution=resolution,
            font_size=caption_font_size
        )
        
        print(f"  ✅ Captions generated in {time.time() - stage_start:.1f}s")
    
    # --- Stage 5: Video Assembly ---
    print("\n🎬 Stage 5/5: Assembling final video...")
    stage_start = time.time()
    
    from scripts.assemble_video import assemble_video
    
    assemble_video(
        avatar_video=avatar_path,
        audio_path=voice_path,
        caption_data=caption_data,
        output_path=output_path,
        topic=topic,
        config=config
    )
    
    print(f"  ✅ Video assembled in {time.time() - stage_start:.1f}s")
    
    # ===== PIPELINE COMPLETE =====
    total_time = time.time() - start_time
    file_size = os.path.getsize(output_path) / (1024 * 1024)
    
    print("\n" + "=" * 60)
    print("🎉 PIPELINE COMPLETE!")
    print("=" * 60)
    print(f"📁 Output: {output_path}")
    print(f"📊 Size: {file_size:.1f} MB")
    print(f"⏱  Duration: {audio_duration:.1f}s")
    print(f"🕐 Total pipeline time: {total_time:.1f}s")
    print(f"\nIntermediate files in: {temp_dir}/")
    print("=" * 60)
    
    return output_path


def _create_placeholder_avatar(output_path: str):
    """Generate a simple placeholder avatar image."""
    from PIL import Image, ImageDraw, ImageFont
    
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    
    size = 512
    img = Image.new("RGBA", (size, size), (26, 26, 46, 255))
    draw = ImageDraw.Draw(img)
    
    # Draw a stylized face silhouette
    center = size // 2
    
    # Head circle
    head_r = 140
    draw.ellipse(
        [center - head_r, 60, center + head_r, 60 + head_r * 2],
        fill=(60, 70, 120), outline=(100, 120, 200), width=3
    )
    
    # Body/shoulders
    draw.ellipse(
        [center - 200, 300, center + 200, 600],
        fill=(50, 60, 110), outline=(80, 100, 180), width=3
    )
    
    # Eyes
    eye_y = 170
    for ex in [center - 45, center + 45]:
        draw.ellipse([ex - 15, eye_y - 10, ex + 15, eye_y + 10],
                     fill=(150, 180, 255))
        draw.ellipse([ex - 5, eye_y - 5, ex + 5, eye_y + 5],
                     fill=(20, 20, 40))
    
    # Mouth
    draw.arc([center - 30, 220, center + 30, 260],
             0, 180, fill=(150, 160, 200), width=3)
    
    # Microphone icon
    mic_x, mic_y = center + 120, 280
    draw.rounded_rectangle(
        [mic_x - 10, mic_y - 25, mic_x + 10, mic_y + 10],
        radius=10, fill=(200, 50, 50)
    )
    draw.line([mic_x, mic_y + 10, mic_x, mic_y + 30], fill=(200, 50, 50), width=3)
    draw.arc([mic_x - 15, mic_y, mic_x + 15, mic_y + 25],
             0, 180, fill=(200, 50, 50), width=2)
    
    # "AI" text on forehead
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    draw.text((center, 110), "AI", fill=(180, 200, 255), font=font, anchor="mm")
    
    img.save(output_path, "PNG")
    print(f"  Placeholder avatar saved: {output_path}")


if __name__ == "__main__":
    main()
