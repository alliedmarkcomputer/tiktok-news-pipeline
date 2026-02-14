#!/usr/bin/env python3
"""
Caption Generation Module
Uses OpenAI Whisper to transcribe audio and generate word-level timestamps.
Outputs SRT and ASS subtitle files.
"""

import os
import sys
import json
import re


def generate_captions_whisper(audio_path: str, output_dir: str,
                               model_size: str = "base") -> dict:
    """
    Generate captions using OpenAI Whisper.
    
    Args:
        audio_path: Path to audio file
        output_dir: Directory for output files
        model_size: Whisper model size (tiny, base, small, medium, large)
    
    Returns:
        dict with 'segments' (list of {start, end, text}) and 'words' if available
    """
    try:
        import whisper
    except ImportError:
        print("  Whisper not installed. Install with: pip install openai-whisper")
        raise
    
    print(f"  Loading Whisper model ({model_size})...")
    model = whisper.load_model(model_size)
    
    print(f"  Transcribing audio: {audio_path}")
    result = model.transcribe(
        audio_path,
        word_timestamps=True,
        verbose=False
    )
    
    # Extract segments with word-level timestamps
    caption_data = {
        "text": result["text"],
        "segments": [],
        "words": []
    }
    
    for segment in result["segments"]:
        seg_data = {
            "start": segment["start"],
            "end": segment["end"],
            "text": segment["text"].strip()
        }
        caption_data["segments"].append(seg_data)
        
        # Extract word-level timestamps if available
        if "words" in segment:
            for word in segment["words"]:
                caption_data["words"].append({
                    "word": word["word"].strip(),
                    "start": word["start"],
                    "end": word["end"]
                })
    
    print(f"  Transcribed {len(caption_data['segments'])} segments, "
          f"{len(caption_data['words'])} words")
    
    return caption_data


def generate_captions_from_script(script_data: dict, audio_duration: float) -> dict:
    """
    Fallback: Generate approximate captions from the script data
    when Whisper is not available.
    
    Distributes words evenly across the audio duration.
    """
    print("  Generating captions from script text (approximate timing)...")
    
    full_text = script_data.get("full_script", "")
    words = full_text.split()
    total_words = len(words)
    
    if total_words == 0:
        return {"text": "", "segments": [], "words": []}
    
    # Time per word
    time_per_word = audio_duration / total_words
    
    caption_data = {
        "text": full_text,
        "segments": [],
        "words": []
    }
    
    # Generate word timestamps
    for i, word in enumerate(words):
        start = i * time_per_word
        end = (i + 1) * time_per_word
        caption_data["words"].append({
            "word": word,
            "start": round(start, 3),
            "end": round(end, 3)
        })
    
    # Group into segments (~5-8 words each)
    words_per_segment = 6
    for i in range(0, total_words, words_per_segment):
        chunk = words[i:i + words_per_segment]
        start = i * time_per_word
        end = min((i + len(chunk)) * time_per_word, audio_duration)
        caption_data["segments"].append({
            "start": round(start, 3),
            "end": round(end, 3),
            "text": " ".join(chunk)
        })
    
    print(f"  Generated {len(caption_data['segments'])} approximate caption segments")
    
    return caption_data


def format_srt_time(seconds: float) -> str:
    """Format seconds as SRT timestamp: HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_ass_time(seconds: float) -> str:
    """Format seconds as ASS timestamp: H:MM:SS.cc"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int((seconds % 1) * 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def save_srt(caption_data: dict, output_path: str):
    """Save captions as SRT file."""
    with open(output_path, "w", encoding="utf-8") as f:
        for i, segment in enumerate(caption_data["segments"], 1):
            start = format_srt_time(segment["start"])
            end = format_srt_time(segment["end"])
            text = segment["text"]
            f.write(f"{i}\n{start} --> {end}\n{text}\n\n")
    
    print(f"  SRT saved: {output_path}")


def save_ass(caption_data: dict, output_path: str,
             font_size: int = 52, font_color: str = "&H00FFFFFF",
             bg_color: str = "&H80000000", resolution: tuple = (1080, 1920)):
    """
    Save captions as ASS (Advanced SubStation Alpha) file with styling.
    """
    width, height = resolution
    margin_v = int(height * 0.22)  # bottom margin
    margin_h = int(width * 0.08)
    
    header = f"""[Script Info]
Title: TikTok News Captions
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},{font_color},&H000000FF,&H00000000,{bg_color},-1,0,0,0,100,100,0,0,3,3,0,2,{margin_h},{margin_h},{margin_v},1
Style: Highlight,Arial,{font_size + 4},&H0000CCFF,&H000000FF,&H00000000,{bg_color},-1,0,0,0,100,100,0,0,3,3,0,2,{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(header)
        
        for segment in caption_data["segments"]:
            start = format_ass_time(segment["start"])
            end = format_ass_time(segment["end"])
            # Clean text for ASS format
            text = segment["text"].replace("\n", "\\N")
            f.write(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}\n")
    
    print(f"  ASS saved: {output_path}")


def save_word_json(caption_data: dict, output_path: str):
    """Save word-level timestamps as JSON for video assembly."""
    with open(output_path, "w") as f:
        json.dump(caption_data, f, indent=2)
    print(f"  Word timestamps saved: {output_path}")


def generate_captions(audio_path: str, output_dir: str, script_data: dict = None,
                      audio_duration: float = None, model_size: str = "base",
                      resolution: tuple = (1080, 1920),
                      font_size: int = 52) -> dict:
    """
    Generate captions from audio file.
    
    Args:
        audio_path: Path to audio file
        output_dir: Directory for output files
        script_data: Optional script data for fallback caption generation
        audio_duration: Audio duration in seconds (for fallback)
        model_size: Whisper model size
        resolution: Video resolution for ASS formatting
        font_size: Caption font size
    
    Returns:
        dict with caption data
    """
    os.makedirs(output_dir, exist_ok=True)
    
    caption_data = None
    
    # Try Whisper first
    try:
        caption_data = generate_captions_whisper(audio_path, output_dir, model_size)
    except (ImportError, Exception) as e:
        print(f"  Whisper unavailable: {e}")
        
        # Fallback to script-based captions
        if script_data and audio_duration:
            caption_data = generate_captions_from_script(script_data, audio_duration)
        else:
            raise RuntimeError(
                "Whisper not available and no script data for fallback. "
                "Install whisper: pip install openai-whisper"
            )
    
    # Save all formats
    save_srt(caption_data, os.path.join(output_dir, "captions.srt"))
    save_ass(caption_data, os.path.join(output_dir, "captions.ass"),
             font_size=font_size, resolution=resolution)
    save_word_json(caption_data, os.path.join(output_dir, "captions.json"))
    
    return caption_data


# --- Standalone usage ---
if __name__ == "__main__":
    if len(sys.argv) < 2:
        audio = "temp/voice.wav"
        if not os.path.exists(audio):
            print("Usage: python generate_captions.py <audio_path> [output_dir]")
            sys.exit(1)
        print(f"Using default audio: {audio}")
    else:
        audio = sys.argv[1]
    
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "temp"
    
    # Try to load script for fallback
    script = None
    dur = None
    if os.path.exists("temp/script.json"):
        with open("temp/script.json") as f:
            script = json.load(f)
    
    # Get audio duration
    try:
        import wave
        with wave.open(audio) as w:
            dur = w.getnframes() / w.getframerate()
    except Exception:
        dur = 60.0  # fallback estimate
    
    captions = generate_captions(audio, out_dir, script_data=script, audio_duration=dur)
    print(f"\nCaptions generated: {len(captions['segments'])} segments")
    print(f"Full text: {captions['text'][:200]}...")
