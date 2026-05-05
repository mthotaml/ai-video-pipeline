"""
main.py — FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000

The video generation pipeline runs in a background thread so the API
stays responsive while Gemini / ElevenLabs / Pexels / MoviePy do their work.
"""

import asyncio
import json
import os
from datetime import datetime
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .config import config
from .database import SessionLocal, get_db, init_db
from .models import GenerateVideoRequest, JobDB, JobResponse
from .services.cost_service import CostService
from .services.elevenlabs_service import ElevenLabsService
from .services.gemini_service import GeminiService
from .services.pexels_service import PexelsService
from .services.renderer_service import get_renderer

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Video Pipeline",
    description="Generate AI-powered short videos from a topic.",
    version="1.0.0",
)


@app.on_event("startup")
async def startup_event():
    """Create output directory and initialise the database."""
    os.makedirs(config.OUTPUTS_DIR, exist_ok=True)
    init_db()
    mode = "MOCK" if config.MOCK_MODE else "LIVE"
    print(f"[App] Started in {mode} mode  —  outputs → ./{config.OUTPUTS_DIR}/")


# ── Static / output file serving ─────────────────────────────────────────────

# Serves /static/styles.css, /static/app.js, etc.
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/outputs/{filename}", include_in_schema=False)
async def serve_output(filename: str):
    """Stream a generated asset (MP3, MP4, JPEG …) from the outputs folder."""
    path = os.path.join(config.OUTPUTS_DIR, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path)


@app.get("/", include_in_schema=False)
async def root():
    """Serve the single-page frontend."""
    return FileResponse("app/static/index.html")


# ── API routes ────────────────────────────────────────────────────────────────

@app.post("/api/generate-video", summary="Start a new video generation job")
async def generate_video(
    request: GenerateVideoRequest,
    db: Session = Depends(get_db),
):
    """
    Accepts a topic + options, creates a job record, kicks off the pipeline
    in a background thread, and immediately returns the job_id for polling.
    """
    cost = CostService.estimate_cost(request.duration)

    job = JobDB(
        topic=request.topic,
        tone=request.tone,
        duration=request.duration,
        voice=request.voice,
        status="queued",
        estimated_cost_low=cost["total_low"],
        estimated_cost_high=cost["total_high"],
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    job_id = job.job_id

    # Run the blocking pipeline in a thread pool so FastAPI stays responsive
    asyncio.get_event_loop().run_in_executor(
        None,
        run_pipeline,
        job_id,
        request.topic,
        request.tone,
        request.duration,
        request.voice,
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "estimated_cost": cost,
        "message": "Pipeline started. Poll /api/jobs/{job_id} for progress.",
    }


@app.get("/api/jobs/{job_id}", response_model=JobResponse, summary="Get job status")
async def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(JobDB).filter(JobDB.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/api/jobs", response_model=List[JobResponse], summary="List recent jobs")
async def list_jobs(db: Session = Depends(get_db)):
    return db.query(JobDB).order_by(JobDB.created_at.desc()).limit(50).all()


# ── Pipeline ──────────────────────────────────────────────────────────────────

def run_pipeline(job_id: str, topic: str, tone: str, duration: int, voice: str) -> None:
    """
    Synchronous pipeline that runs in a thread:
        scripting → audio → media → rendering → completed (or failed)

    Each step updates the job's status in SQLite so the frontend can poll progress.
    """
    db = SessionLocal()

    def update(status: str, **fields):
        """Helper: update the job row and commit."""
        job = db.query(JobDB).filter(JobDB.job_id == job_id).first()
        if job:
            job.status = status
            job.updated_at = datetime.utcnow()
            for key, value in fields.items():
                setattr(job, key, value)
            db.commit()

    try:
        # ── 1. Script generation (Gemini) ─────────────────────────────────────
        print(f"[Pipeline {job_id[:8]}] Generating script …")
        update("scripting")

        script_data = GeminiService().generate_script(topic, tone, duration)
        update("audio", script_json=json.dumps(script_data, indent=2))

        # ── 2. Voiceover (ElevenLabs) ─────────────────────────────────────────
        print(f"[Pipeline {job_id[:8]}] Generating audio …")

        audio_path = ElevenLabsService().generate_audio(
            script_data["script"], voice, job_id
        )
        # audio_path is None when ElevenLabs is skipped — that's fine
        update("media", audio_path=os.path.basename(audio_path) if audio_path else None)

        # ── 3. Stock media (Pexels) ───────────────────────────────────────────
        print(f"[Pipeline {job_id[:8]}] Fetching stock media …")

        media_files = PexelsService().fetch_media(script_data["scenes"], job_id)
        update("rendering")

        # ── 4. Render video (MoviePy) ─────────────────────────────────────────
        print(f"[Pipeline {job_id[:8]}] Rendering video …")

        video_path = get_renderer().render(
            script_data, audio_path, media_files, job_id, duration
        )

        update("completed", video_path=os.path.basename(video_path))
        print(f"[Pipeline {job_id[:8]}] ✓ Completed → {os.path.basename(video_path)}")

    except Exception as exc:
        print(f"[Pipeline {job_id[:8]}] ✗ Failed: {exc}")
        update("failed", error_message=str(exc))

    finally:
        db.close()
