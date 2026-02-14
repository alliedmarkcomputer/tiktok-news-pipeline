#!/usr/bin/env python3
"""
Voice Synthesis Module
Generates speech audio from script text.
Primary: Chatterbox TTS (GPU required)
Fallback: Edge TTS (works anywhere)
"""

import os
import sys
import asyncio
import json


def generate_voice_chatterbox(text: str, voice_sample: str, output_path: str) -> bool:
    """
    Generate voice using Chatterbox TTS.
    Requires GPU and chatterbox-tts package.
    
    Args:
        text: Script text to synthesize
        voice_sample: Path to voice sample WAV file
        output_path: Output WAV file path
    
    Returns:
        True if successful, False if failed
    """
    try:
        import torch
        import torchaudio
        from chatterbox.tts import ChatterboxTTS
        
        if not torch.cuda.is_available():
            print("  Chatterbox: No GPU available, skipping...")
            return False
        
        print("  Using Chatterbox TTS (GPU detected)...")
        
        model = ChatterboxTTS.from_pretrained(device="cuda")
        
        # Generate with voice cloning if sample provided
        if voice_sample and os.path.exists(voice_sample):
            print(f"  Cloning voice from: {voice_sample}")
            wav = model.generate(text, audio_prompt_path=voice_sample)
        else:
            print("  Using default voice (no sample provided)")
            wav = model.generate(text)
        
        torchaudio.save(output_path, wav, model.sr)
        print(f"  Chatterbox audio saved: {output_path}")
        return True
        
    except ImportError:
        print("  Chatterbox TTS not installed, skipping...")
        return False
    except Exception as e:
        print(f"  Chatterbox TTS failed: {e}")
        return False


async def _generate_edge_tts(text: str, voice: str, output_path: str):
    """Internal async Edge TTS generation."""
    import edge_tts
    
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)


def generate_voice_edge(text: str, output_path: str,
                        voice: str = "en-US-GuyNeural") -> bool:
    """
    Generate voice using Edge TTS (free, no GPU needed).
    
    Args:
        text: Script text to synthesize
        output_path: Output MP3 file path
        voice: Edge TTS voice name
    
    Returns:
        True if successful, False if failed
    """
    try:
        import edge_tts  # noqa: F401
        
        print(f"  Using Edge TTS (voice: {voice})...")
        
        # Run async Edge TTS
        asyncio.run(_generate_edge_tts(text, voice, output_path))
        
        print(f"  Edge TTS audio saved: {output_path}")
        return True
        
    except ImportError:
        print("  Edge TTS not installed! Install with: pip install edge-tts")
        return False
    except Exception as e:
        print(f"  Edge TTS failed: {e}")
        return False


def convert_to_wav(input_path: str, output_path: str) -> str:
    """Convert audio file to WAV format using ffmpeg."""
    import subprocess
    
    if input_path.endswith(".wav"):
        return input_path
    
    print(f"  Converting {input_path} to WAV...")
    try:
        subprocess.run([
            "ffmpeg", "-y", "-i", input_path,
            "-ar", "16000", "-ac", "1",
            output_path
        ], capture_output=True, check=True)
        print(f"  Converted to: {output_path}")
        return output_path
    except FileNotFoundError:
        # ffmpeg not available, try pydub
        try:
            from pydub import AudioSegment
            audio = AudioSegment.from_file(input_path)
            audio = audio.set_frame_rate(16000).set_channels(1)
            audio.export(output_path, format="wav")
            print(f"  Converted to: {output_path}")
            return output_path
        except ImportError:
            print("  Warning: Cannot convert audio (no ffmpeg or pydub)")
            return input_path


def generate_voice(text: str, output_path: str, voice_sample: str = None,
                   engine: str = "auto", edge_voice: str = "en-US-GuyNeural") -> str:
    """
    Generate voice audio from text.
    
    Args:
        text: Script text to synthesize
        output_path: Base output path (extension may change)
        voice_sample: Path to voice sample for cloning (Chatterbox only)
        engine: "chatterbox", "edge", or "auto"
        edge_voice: Voice name for Edge TTS fallback
    
    Returns:
        Path to generated audio file
    """
    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    
    wav_path = os.path.splitext(output_path)[0] + ".wav"
    mp3_path = os.path.splitext(output_path)[0] + ".mp3"
    
    success = False
    result_path = None
    
    # Try Chatterbox first if requested
    if engine in ("chatterbox", "auto"):
        success = generate_voice_chatterbox(text, voice_sample, wav_path)
        if success:
            result_path = wav_path
    
    # Fall back to Edge TTS
    if not success and engine in ("edge", "auto"):
        success = generate_voice_edge(text, mp3_path, voice=edge_voice)
        if success:
            # Convert to WAV for downstream compatibility
            result_path = convert_to_wav(mp3_path, wav_path)
    
    if not success:
        raise RuntimeError(
            "All TTS engines failed! Install edge-tts: pip install edge-tts"
        )
    
    return result_path


# --- Standalone usage ---
if __name__ == "__main__":
    if len(sys.argv) < 2:
        # Try to read from script.json
        script_path = "temp/script.json"
        if os.path.exists(script_path):
            with open(script_path) as f:
                script = json.load(f)
            text = script["full_script"]
            print(f"Read script from {script_path}")
        else:
            print("Usage: python generate_voice.py \"Text to speak\"")
            print("   or: python generate_voice.py  (reads from temp/script.json)")
            sys.exit(1)
    else:
        text = sys.argv[1]
    
    engine = sys.argv[2] if len(sys.argv) > 2 else "auto"
    voice_sample = sys.argv[3] if len(sys.argv) > 3 else None
    
    output = generate_voice(
        text=text,
        output_path="temp/voice.wav",
        voice_sample=voice_sample,
        engine=engine
    )
    print(f"\nVoice generated: {output}")
    
    # Print duration
    try:
        import wave
        with wave.open(output) as w:
            frames = w.getnframes()
            rate = w.getframerate()
            duration = frames / rate
            print(f"Duration: {duration:.1f}s")
    except Exception:
        pass
