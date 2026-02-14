#!/usr/bin/env python3
"""
Script Generation Module
Generates TikTok news scripts using Claude API.
Output: structured JSON with hook, body segments, and closing.
"""

import json
import os
import sys
import subprocess

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False


SYSTEM_PROMPT = """You are a viral TikTok news content creator. Your style is:
- Fast-paced, punchy, and opinionated
- Like a mix between a news anchor and a finance bro
- Use short, impactful sentences
- Start with a HOOK that grabs attention in the first 2 seconds
- Include surprising facts or bold takes
- End with a call-to-action or thought-provoking closer
- NO hashtags, NO emojis in the script text
- Speak naturally — contractions, casual tone, but still authoritative
- Target audience: 18-35 year olds who scroll fast

You MUST respond with valid JSON only. No markdown fences, no extra text."""

USER_PROMPT_TEMPLATE = """Write a TikTok news script about: {topic}

Target duration: {duration} seconds (approximately {word_count} words total).

Respond with this exact JSON structure:
{{
  "title": "short catchy title for the video",
  "hook": {{
    "text": "attention-grabbing opening line (2-4 seconds)",
    "estimated_duration": 3
  }},
  "segments": [
    {{
      "text": "segment text here",
      "estimated_duration": 8
    }}
  ],
  "closing": {{
    "text": "strong closing line with CTA",
    "estimated_duration": 4
  }},
  "full_script": "the complete script as one continuous text for TTS",
  "total_estimated_duration": 45
}}

Rules:
- 3-5 body segments
- Each segment should be 1-3 sentences
- Total duration should be {duration} seconds
- full_script combines hook + all segments + closing as natural flowing text
- Make it VIRAL worthy"""


def generate_script(topic: str, max_duration: int = 60, target_wpm: int = 170,
                    api_key: str = None) -> dict:
    """
    Generate a TikTok news script using Claude.
    
    Args:
        topic: The news topic to create a script about
        max_duration: Target duration in seconds
        target_wpm: Target words per minute
        api_key: Anthropic API key (falls back to env var)
    
    Returns:
        dict with script structure
    """
    word_count = int(max_duration * target_wpm / 60)
    
    user_prompt = USER_PROMPT_TEMPLATE.format(
        topic=topic,
        duration=max_duration,
        word_count=word_count
    )
    
    # Try Anthropic API first, then fall back to clawdbot CLI
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    response_text = None
    
    if key and HAS_ANTHROPIC:
        try:
            client = anthropic.Anthropic(api_key=key)
            print(f"  Calling Claude API for topic: {topic[:80]}...")
            message = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1500,
                system=SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            response_text = message.content[0].text.strip()
        except Exception as e:
            print(f"  Anthropic API failed ({e}), trying clawdbot CLI fallback...")
    
    if response_text is None:
        # Fallback: use clawdbot's built-in Claude access via subprocesses
        # We write a combined prompt and pipe it through a simple HTTP call to the gateway
        print(f"  Using local script generation for topic: {topic[:80]}...")
        combined_prompt = f"{SYSTEM_PROMPT}\n\n{user_prompt}"
        
        # Try using curl to the local clawdbot gateway
        gateway_url = "http://127.0.0.1:18789"
        try:
            import urllib.request
            import urllib.parse
            
            # Read gateway token
            with open(os.path.expanduser("~/.clawdbot/clawdbot.json")) as f:
                config = json.load(f)
            gw_token = config.get("gateway", {}).get("auth", {}).get("token", "")
            
            payload = json.dumps({
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1500,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_prompt}]
            }).encode()
            
            req = urllib.request.Request(
                f"{gateway_url}/v1/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {gw_token}"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read())
                response_text = result["choices"][0]["message"]["content"].strip()
        except Exception as e2:
            print(f"  Gateway fallback also failed ({e2}), generating template script...")
            # Ultimate fallback: generate a template script
            response_text = json.dumps({
                "title": topic[:50],
                "hook": {"text": f"Breaking news that could change everything. {topic}.", "estimated_duration": 4},
                "segments": [
                    {"text": f"Here's what you need to know about {topic}. The market is reacting and experts are weighing in.", "estimated_duration": 10},
                    {"text": "This could have major implications for your portfolio and the broader economy. Smart money is already moving.", "estimated_duration": 10},
                    {"text": "The key takeaway? Stay informed, stay ahead. This is exactly the kind of shift that separates winners from the rest.", "estimated_duration": 10}
                ],
                "closing": {"text": "Follow for more market updates and financial news that actually matters. Don't sleep on this.", "estimated_duration": 5},
                "full_script": f"Breaking news that could change everything. {topic}. Here's what you need to know. The market is reacting and experts are weighing in. This could have major implications for your portfolio and the broader economy. Smart money is already moving. The key takeaway? Stay informed, stay ahead. This is exactly the kind of shift that separates winners from the rest. Follow for more market updates and financial news that actually matters. Don't sleep on this.",
                "total_estimated_duration": 39
            })
    
    # Clean up response - remove markdown fences if present
    if response_text.startswith("```"):
        lines = response_text.split("\n")
        # Remove first and last lines (fences)
        lines = [l for l in lines if not l.strip().startswith("```")]
        response_text = "\n".join(lines)
    
    try:
        script_data = json.loads(response_text)
    except json.JSONDecodeError as e:
        print(f"  Warning: Failed to parse JSON response, attempting fix...")
        # Try to extract JSON from response
        start = response_text.find("{")
        end = response_text.rfind("}") + 1
        if start >= 0 and end > start:
            script_data = json.loads(response_text[start:end])
        else:
            raise ValueError(f"Could not parse script response: {e}")
    
    # Validate required fields
    required_fields = ["hook", "segments", "closing", "full_script"]
    for field in required_fields:
        if field not in script_data:
            raise ValueError(f"Script missing required field: {field}")
    
    if "title" not in script_data:
        script_data["title"] = topic[:50]
    
    # Calculate total duration if not provided
    if "total_estimated_duration" not in script_data:
        total = script_data["hook"].get("estimated_duration", 3)
        total += sum(s.get("estimated_duration", 8) for s in script_data["segments"])
        total += script_data["closing"].get("estimated_duration", 4)
        script_data["total_estimated_duration"] = total
    
    word_count = len(script_data["full_script"].split())
    print(f"  Script generated: {word_count} words, ~{script_data['total_estimated_duration']}s estimated")
    
    return script_data


def save_script(script_data: dict, output_path: str):
    """Save script data to JSON file."""
    with open(output_path, "w") as f:
        json.dump(script_data, f, indent=2)
    print(f"  Script saved to: {output_path}")


# --- Standalone usage ---
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python generate_script.py \"Your news topic here\"")
        sys.exit(1)
    
    topic = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    
    script = generate_script(topic, max_duration=duration)
    
    # Print formatted script
    print("\n" + "=" * 60)
    print(f"Title: {script['title']}")
    print("=" * 60)
    print(f"\n[HOOK] {script['hook']['text']}")
    for i, seg in enumerate(script['segments'], 1):
        print(f"\n[SEGMENT {i}] {seg['text']}")
    print(f"\n[CLOSING] {script['closing']['text']}")
    print(f"\n{'=' * 60}")
    print(f"Full script:\n{script['full_script']}")
    print(f"\nEstimated duration: {script['total_estimated_duration']}s")
    
    # Save to file
    save_script(script, "temp/script.json")
