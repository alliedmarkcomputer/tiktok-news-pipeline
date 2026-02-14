#!/bin/bash
# TikTok News Video Pipeline - Setup Script
# Run this once to set up the environment

set -e

echo "========================================="
echo "TikTok News Video Pipeline - Setup"
echo "========================================="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Create directories
echo "Creating directories..."
mkdir -p assets output temp

# Check Python
echo "Checking Python..."
python3 --version || { echo "ERROR: Python 3 required"; exit 1; }

# Install ffmpeg if not available
if ! command -v ffmpeg &> /dev/null; then
    echo "Installing ffmpeg..."
    if command -v apt-get &> /dev/null; then
        sudo apt-get update && sudo apt-get install -y ffmpeg
    elif command -v brew &> /dev/null; then
        brew install ffmpeg
    else
        echo "WARNING: ffmpeg not found. Please install manually."
        echo "  Ubuntu/Debian: sudo apt install ffmpeg"
        echo "  macOS: brew install ffmpeg"
    fi
else
    echo "ffmpeg: $(ffmpeg -version 2>&1 | head -1)"
fi

# Install Python dependencies
echo ""
echo "Installing Python dependencies..."
pip3 install --user pyyaml Pillow numpy anthropic edge-tts

# Try to install whisper (may need more resources)
echo ""
echo "Installing Whisper (for captions)..."
pip3 install --user openai-whisper 2>/dev/null || {
    echo "WARNING: Whisper installation failed."
    echo "Captions will fall back to script-based timing."
    echo "To install manually: pip install openai-whisper"
}

# Generate placeholder avatar if needed
if [ ! -f "assets/avatar.png" ]; then
    echo ""
    echo "Generating placeholder avatar..."
    python3 -c "
from PIL import Image, ImageDraw, ImageFont
import os

size = 512
img = Image.new('RGBA', (size, size), (26, 26, 46, 255))
draw = ImageDraw.Draw(img)
center = size // 2

# Head
draw.ellipse([center-140, 60, center+140, 340], fill=(60, 70, 120), outline=(100, 120, 200), width=3)
# Body
draw.ellipse([center-200, 300, center+200, 600], fill=(50, 60, 110), outline=(80, 100, 180), width=3)
# Eyes
for ex in [center-45, center+45]:
    draw.ellipse([ex-15, 160, ex+15, 180], fill=(150, 180, 255))
    draw.ellipse([ex-5, 165, ex+5, 175], fill=(20, 20, 40))
# Mouth
draw.arc([center-30, 220, center+30, 260], 0, 180, fill=(150, 160, 200), width=3)

os.makedirs('assets', exist_ok=True)
img.save('assets/avatar.png', 'PNG')
print('Placeholder avatar created: assets/avatar.png')
"
fi

# Check for API key
echo ""
if [ -n "$ANTHROPIC_API_KEY" ]; then
    echo "✅ ANTHROPIC_API_KEY is set"
else
    echo "⚠️  ANTHROPIC_API_KEY not set!"
    echo "   Export it: export ANTHROPIC_API_KEY='sk-ant-...'"
    echo "   Or add to your .bashrc / .zshrc"
fi

echo ""
echo "========================================="
echo "Setup complete!"
echo ""
echo "Usage:"
echo "  python3 generate.py \"Your news topic here\""
echo ""
echo "Optional: Add your own avatar image to assets/avatar.png"
echo "Optional: Add a voice sample to assets/voice_sample.wav"
echo "Optional: Add background music to assets/bgm.mp3"
echo "========================================="
