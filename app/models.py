"""
models.py — SQLAlchemy table definitions + Pydantic request/response schemas.
"""

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator
from sqlalchemy import Column, DateTime, Float, String, Text

from .database import Base


# ── Database model (SQLAlchemy) ───────────────────────────────────────────────

class JobDB(Base):
    __tablename__ = "jobs"

    job_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    topic = Column(String, nullable=False)
    tone = Column(String, default="informative")
    duration = Column(Float, default=60.0)
    voice = Column(String, default="Rachel")

    # Pipeline status: queued → scripting → audio → media → rendering → completed | failed
    status = Column(String, default="queued")

    script_json = Column(Text, nullable=True)    # Gemini output (raw JSON string)
    audio_path = Column(String, nullable=True)   # ElevenLabs MP3 filename
    video_path = Column(String, nullable=True)   # Final MP4 filename

    error_message = Column(Text, nullable=True)

    estimated_cost_low = Column(Float, nullable=True)
    estimated_cost_high = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class GenerateVideoRequest(BaseModel):
    topic: str
    tone: str = "informative"
    duration: int = 60
    voice: str = "Rachel"

    @field_validator("duration")
    @classmethod
    def clamp_duration(cls, v: int) -> int:
        return max(15, min(300, v))  # 15 – 300 seconds


class SceneModel(BaseModel):
    scene_number: int
    voiceover: str
    visual_keywords: List[str]
    on_screen_text: str


class ScriptModel(BaseModel):
    title: str
    hook: str
    script: str
    scenes: List[SceneModel]


class JobResponse(BaseModel):
    job_id: str
    topic: str
    tone: str
    duration: float
    voice: str
    status: str
    script_json: Optional[str] = None
    audio_path: Optional[str] = None
    video_path: Optional[str] = None
    error_message: Optional[str] = None
    estimated_cost_low: Optional[float] = None
    estimated_cost_high: Optional[float] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
