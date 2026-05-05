"""
elevenlabs_service.py — Converts the video script to an MP3 voiceover.

Primary: ElevenLabs API (if key set and plan supports it).
Fallback: edge-tts (Microsoft neural TTS, free, no API key needed).

If both fail, returns None so the renderer still exports a silent video.
"""

import asyncio
import os
from typing import Optional

from ..config import config

# Map friendly voice names → ElevenLabs pre-made voice IDs
VOICE_IDS: dict[str, str] = {
    "Rachel": "21m00Tcm4TlvDq8ikWAM",
    "Drew": "29vD33N1CtxCmqQRPOHJ",
    "Clyde": "2EiwWnXFnvU5JabPnv8n",
    "Paul": "5Q0t7uMcjvnagumLfvZi",
    "Domi": "AZnzlk1XvdvUeBnXmlld",
    "Bella": "EXAVITQu4vr4xnSDxMaL",
    "Antoni": "ErXwobaYiN019PkySvjV",
    "Thomas": "GBv7mTt0atIp3Br8iCZE",
}

# Map voice names → edge-tts voice IDs (Microsoft neural voices)
EDGE_VOICE_IDS: dict[str, str] = {
    "Rachel": "en-US-JennyNeural",
    "Drew": "en-US-GuyNeural",
    "Clyde": "en-US-ChristopherNeural",
    "Paul": "en-US-EricNeural",
    "Domi": "en-US-AriaNeural",
    "Bella": "en-US-MichelleNeural",
    "Antoni": "en-US-BrandonNeural",
    "Thomas": "en-GB-RyanNeural",
}


class ElevenLabsService:
    BASE_URL = "https://api.elevenlabs.io/v1"

    def generate_audio(
        self, script: str, voice_name: str, job_id: str
    ) -> Optional[str]:
        """
        Generate an MP3 voiceover for `script`.
        Tries ElevenLabs first; falls back to edge-tts.
        Returns local file path on success, or None (silent video).
        """
        output_path = os.path.join(config.OUTPUTS_DIR, f"{job_id}_audio.mp3")

        if config.has_elevenlabs():
            result = self._try_elevenlabs(script, voice_name, output_path)
            if result:
                return result

        # edge-tts fallback — always attempt this
        return self._try_edge_tts(script, voice_name, output_path)

    # ── ElevenLabs ────────────────────────────────────────────────────────────

    def _try_elevenlabs(self, script: str, voice_name: str, output_path: str) -> Optional[str]:
        try:
            import requests

            voice_id = VOICE_IDS.get(voice_name, VOICE_IDS["Rachel"])
            url = f"{self.BASE_URL}/text-to-speech/{voice_id}"
            headers = {
                "xi-api-key": config.ELEVENLABS_API_KEY,
                "Content-Type": "application/json",
            }
            payload = {
                "text": script,
                "model_id": "eleven_turbo_v2_5",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
            }

            response = requests.post(url, json=payload, headers=headers, timeout=60)
            response.raise_for_status()

            with open(output_path, "wb") as f:
                f.write(response.content)

            print(f"[ElevenLabs] Audio saved → {output_path}")
            return output_path

        except Exception as exc:
            print(f"[ElevenLabs] Failed ({exc}), trying edge-tts fallback.")
            return None

    # ── edge-tts fallback ─────────────────────────────────────────────────────

    def _try_edge_tts(self, script: str, voice_name: str, output_path: str) -> Optional[str]:
        try:
            import edge_tts  # type: ignore

            voice = EDGE_VOICE_IDS.get(voice_name, "en-US-JennyNeural")

            async def _speak():
                communicate = edge_tts.Communicate(script, voice)
                await communicate.save(output_path)

            asyncio.run(_speak())
            print(f"[edge-tts] Audio saved → {output_path}")
            return output_path

        except Exception as exc:
            print(f"[edge-tts] Audio generation failed ({exc}). Video will be silent.")
            return None
