"""
config.py — Load all environment variables from .env
Each service reads its API key from here. Set MOCK_MODE=true to run
without real API keys (great for UI demos).
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── API Keys ─────────────────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    PEXELS_API_KEY: str = os.getenv("PEXELS_API_KEY", "")

    # ── AWS (optional — set USE_S3=true to enable) ───────────────────────────
    AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID", "")
    AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    AWS_S3_BUCKET: str = os.getenv("AWS_S3_BUCKET", "")
    AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")
    USE_S3: bool = os.getenv("USE_S3", "false").lower() == "true"

    # ── App settings ─────────────────────────────────────────────────────────
    # MOCK_MODE=true → services return fake data so the UI pipeline still works
    MOCK_MODE: bool = os.getenv("MOCK_MODE", "false").lower() == "true"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./video_pipeline.db")
    OUTPUTS_DIR: str = os.getenv("OUTPUTS_DIR", "outputs")

    # ── Renderer selection ────────────────────────────────────────────────────
    # Options: "moviepy" (default) | future: "creatomate" | "shotstack" | "runway"
    RENDERER: str = os.getenv("RENDERER", "moviepy")

    # ── Gemini model ──────────────────────────────────────────────────────────
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # ── Shotstack ─────────────────────────────────────────────────────────────
    SHOTSTACK_API_KEY: str = os.getenv("SHOTSTACK_API_KEY", "")
    SHOTSTACK_ENV: str = os.getenv("SHOTSTACK_ENV", "stage")

    # ── Runway ────────────────────────────────────────────────────────────────
    RUNWAYML_API_SECRET: str = os.getenv("RUNWAYML_API_SECRET", "")

    # ── Helpers ───────────────────────────────────────────────────────────────
    @classmethod
    def has_claude(cls) -> bool:
        return bool(cls.ANTHROPIC_API_KEY) and not cls.MOCK_MODE

    @classmethod
    def has_gemini(cls) -> bool:
        return bool(cls.GEMINI_API_KEY) and not cls.MOCK_MODE

    @classmethod
    def has_elevenlabs(cls) -> bool:
        return bool(cls.ELEVENLABS_API_KEY) and not cls.MOCK_MODE

    @classmethod
    def has_pexels(cls) -> bool:
        return bool(cls.PEXELS_API_KEY) and not cls.MOCK_MODE

    @classmethod
    def has_shotstack(cls) -> bool:
        return bool(cls.SHOTSTACK_API_KEY) and not cls.MOCK_MODE

    @classmethod
    def has_runway(cls) -> bool:
        return bool(cls.RUNWAYML_API_SECRET) and not cls.MOCK_MODE


config = Config()
