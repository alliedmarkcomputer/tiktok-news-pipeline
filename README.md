# 🎬 TikTok News Video Pipeline

Automated pipeline that generates TikTok-style vertical news videos from a single text topic.

```
Input: "Federal Reserve raises interest rates by 0.25%"
Output: 1080x1920 vertical video with AI avatar narrating, captions, and overlays
```

## Quick Start

```bash
# 1. Setup
chmod +x setup.sh && ./setup.sh

# 2. Set your API key
export ANTHROPIC_API_KEY="sk-ant-..."

# 3. Generate a video
python3 generate.py "Federal Reserve raises interest rates by 0.25%"
```

## Architecture

```
Topic string
  → Claude API (script generation)
  → Edge TTS / Chatterbox (voice synthesis)
  → Animated avatar (SadTalker / simple fallback)
  → Whisper (caption generation)
  → FFmpeg + Pillow (video assembly)
  → final_video.mp4
```

## Requirements

- **Python 3.8+**
- **ffmpeg** (for video encoding)
- **ANTHROPIC_API_KEY** environment variable

### Install Dependencies

```bash
# Quick setup (recommended)
./setup.sh

# Or manual install
pip install pyyaml Pillow numpy anthropic edge-tts openai-whisper
sudo apt install ffmpeg  # Ubuntu/Debian
```

## Usage

### Basic
```bash
python3 generate.py "Bitcoin hits $100,000 for the first time"
```

### With Options
```bash
# Shorter video
python3 generate.py "Tesla earnings miss" --duration 30

# Force Edge TTS
python3 generate.py "AI replaces jobs" --engine edge

# Custom output path
python3 generate.py "Stock market crash" --output my_video.mp4

# Skip stages (use existing intermediate files)
python3 generate.py "Topic" --skip-script --skip-voice

# Disable topic banner
python3 generate.py "Topic" --no-banner
```

### Run Individual Stages

Each module can run standalone for testing:

```bash
# Generate script only
python3 -m scripts.generate_script "Your topic here"

# Generate voice from existing script
python3 -m scripts.generate_voice

# Generate avatar from image + audio
python3 -m scripts.generate_avatar assets/avatar.png temp/voice.wav

# Generate captions from audio
python3 -m scripts.generate_captions temp/voice.wav

# Assemble video from all parts
python3 -m scripts.assemble_video temp/avatar.mp4 temp/voice.wav temp/captions.json
```

## Configuration

Edit `config.yaml` to customize:

| Setting | Default | Description |
|---------|---------|-------------|
| `max_duration_seconds` | 60 | Target video duration |
| `tts_engine` | auto | `chatterbox`, `edge`, or `auto` |
| `edge_tts_voice` | en-US-GuyNeural | Edge TTS voice |
| `resolution` | [1080, 1920] | Video resolution (vertical) |
| `fps` | 25 | Frames per second |
| `caption_font_size` | 52 | Caption text size |
| `background_gradient` | true | Use gradient background |
| `show_topic_banner` | true | Show breaking news banner |

## Customization

### Add Your Avatar
Replace `assets/avatar.png` with your own image (ideally 512x512, face centered).

### Add Voice Sample
For voice cloning with Chatterbox TTS (GPU required):
1. Record a 10-30 second WAV file of the target voice
2. Save as `assets/voice_sample.wav`
3. Set `tts_engine: chatterbox` in config.yaml

### Add Background Music
Place an MP3 file at `assets/bgm.mp3` — it will automatically be mixed at low volume.

### SadTalker Setup (Advanced)
For realistic lip-synced avatar animation:

```bash
cd ~
git clone https://github.com/OpenTalker/SadTalker.git
cd SadTalker
pip install -r requirements.txt
# Download pretrained models (see SadTalker README)
bash scripts/download_models.sh
```

Then set `avatar_engine: sadtalker` in config.yaml.

## File Structure

```
tiktok-pipeline/
├── generate.py              # Main entry point
├── config.yaml              # Configuration
├── requirements.txt         # Python dependencies
├── setup.sh                 # One-command setup
├── README.md                # This file
├── scripts/
│   ├── generate_script.py   # Claude API script generation
│   ├── generate_voice.py    # TTS voice synthesis
│   ├── generate_avatar.py   # Avatar animation
│   ├── generate_captions.py # Whisper caption generation
│   └── assemble_video.py    # FFmpeg video assembly
├── assets/
│   ├── avatar.png           # Avatar image
│   ├── voice_sample.wav     # Voice sample (optional)
│   └── bgm.mp3             # Background music (optional)
├── output/                  # Final videos
└── temp/                    # Intermediate files (for debugging)
```

## Troubleshooting

### "No Anthropic API key found"
```bash
export ANTHROPIC_API_KEY="sk-ant-api03-..."
```

### "ffmpeg not found"
```bash
sudo apt install ffmpeg    # Ubuntu/Debian
brew install ffmpeg         # macOS
```

### Whisper out of memory
Use a smaller model: edit `generate_captions.py` and change `model_size="tiny"`
Or the pipeline will automatically fall back to script-based timing.

### Video looks choppy
- Increase `fps` in config.yaml (25 → 30)
- The simple avatar engine is intentionally lightweight; use SadTalker for better results

### Edge TTS not working
```bash
pip install --upgrade edge-tts
# Test: edge-tts --text "Hello world" --write-media test.mp3
```

## Pipeline Stages

1. **Script Generation** — Claude writes a punchy, opinionated TikTok script (~45-60s)
2. **Voice Synthesis** — Text-to-speech with Chatterbox (GPU) or Edge TTS (fallback)
3. **Avatar Animation** — Animated talking head from static image
4. **Caption Generation** — Whisper transcription with word-level timestamps
5. **Video Assembly** — Composites everything into 1080x1920 vertical video with overlays
