"""
gemini_service.py — Generates a structured video script using Claude (Anthropic).

Kept the original class name so main.py needs no changes.

If ANTHROPIC_API_KEY is missing or MOCK_MODE=true, returns a pre-built mock
script so the rest of the pipeline can still run end-to-end.
"""

import json
import math
from typing import Any, Dict

from ..config import config

# Pre-built mock returned when no API key is configured
_MOCK_SCRIPT = {
    "title": "The Future of Artificial Intelligence",
    "hook": "What if machines could think, learn, and create just like humans?",
    "script": (
        "Artificial intelligence is transforming every aspect of our world. "
        "From healthcare diagnostics to creative arts, AI is pushing boundaries "
        "we once thought impossible. Machine learning models now outperform humans "
        "at specific tasks — from detecting cancer in scans to composing music. "
        "But this is only the beginning. The real question isn't whether AI will "
        "change your industry — it's whether you'll be ready when it does."
    ),
    "scenes": [
        {
            "scene_number": 1,
            "voiceover": "What if machines could think, learn, and create just like humans?",
            "visual_keywords": ["artificial intelligence", "robot", "neural network"],
            "on_screen_text": "The AI Revolution",
        },
        {
            "scene_number": 2,
            "voiceover": "From healthcare to creative arts, AI is pushing every boundary.",
            "visual_keywords": ["medical technology", "digital art", "data visualization"],
            "on_screen_text": "AI Is Everywhere",
        },
        {
            "scene_number": 3,
            "voiceover": "Machine learning models now outperform humans at specific tasks.",
            "visual_keywords": ["machine learning", "computer chip", "data center"],
            "on_screen_text": "Superhuman Performance",
        },
        {
            "scene_number": 4,
            "voiceover": "The real question is — will you be ready when it transforms your industry?",
            "visual_keywords": ["future city", "technology innovation", "business growth"],
            "on_screen_text": "Are You Ready?",
        },
    ],
}

# Stable system prompt — cached across calls via cache_control ephemeral
_SYSTEM_PROMPT = """You are a professional video scriptwriter who produces concise, engaging short-form video scripts.

Always respond with ONLY valid JSON — no markdown fences, no explanation, no preamble.

The JSON must match this exact shape:
{
  "title": "Video title",
  "hook": "One compelling opening sentence",
  "script": "Full narration as one cohesive paragraph",
  "scenes": [
    {
      "scene_number": 1,
      "voiceover": "Narrator text for this scene",
      "visual_keywords": ["keyword1", "keyword2", "keyword3"],
      "on_screen_text": "Short bold caption"
    }
  ]
}

Rules:
- visual_keywords should work well as Pexels stock-video search terms
- on_screen_text must be 6 words or fewer
- scene voiceovers together should equal the full script narration"""


class GeminiService:
    def generate_script(self, topic: str, tone: str, duration: int) -> Dict[str, Any]:
        """
        Call Claude to produce a structured JSON script for the video.
        Falls back to _MOCK_SCRIPT if the API key is absent.
        """
        if not config.has_claude():
            print("[Script] No Anthropic API key — using mock script.")
            mock = dict(_MOCK_SCRIPT)
            mock["title"] = f"About: {topic}"
            mock["scenes"] = _MOCK_SCRIPT["scenes"][: max(2, duration // 20)]
            return mock

        try:
            import anthropic

            client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            num_scenes = max(2, math.ceil(duration / 20))

            user_prompt = (
                f'Create a script for a short video about: "{topic}"\n'
                f"Tone: {tone}\n"
                f"Target duration: ~{duration} seconds\n"
                f"Number of scenes: {num_scenes}"
            )

            response = client.messages.create(
                model="claude-opus-4-7",
                max_tokens=2048,
                system=[
                    {
                        "type": "text",
                        "text": _SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": user_prompt}],
            )

            raw = response.content[0].text.strip()

            # Strip markdown fences if present
            if raw.startswith("```"):
                parts = raw.split("```")
                raw = parts[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()

            return json.loads(raw)

        except Exception as exc:
            raise RuntimeError(f"Claude script generation failed: {exc}") from exc
