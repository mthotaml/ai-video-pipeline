"""
runway_renderer.py — AI video clip generation via Runway Gen-3 Alpha Turbo.

For each scene, generates a 10-second AI video clip from the scene's
visual keywords and voiceover text, then delegates final assembly
(looping, text overlays, audio) to MoviePyRenderer.

Cost: ~$0.10/second of Runway-generated video (~$1 per scene at 10s).
"""

import os
import time
from typing import Any, Dict, List, Optional

import requests

from ..config import config
from .renderer_service import BaseRenderer, MoviePyRenderer

API_BASE = "https://api.dev.runwayml.com/v1"
RUNWAY_VERSION = "2024-11-06"
CLIP_DURATION = 10  # seconds — Runway Gen-3 max per generation


class RunwayRenderer(BaseRenderer):
    """
    Generates AI video clips with Runway Gen-3 Alpha Turbo,
    then assembles the final video with MoviePy.
    """

    def __init__(self):
        self.headers = {
            "Authorization": f"Bearer {config.RUNWAYML_API_SECRET}",
            "Content-Type": "application/json",
            "X-Runway-Version": RUNWAY_VERSION,
        }

    def render(
        self,
        script_data: Dict[str, Any],
        audio_path: Optional[str],
        media_files: List[Optional[str]],
        job_id: str,
        total_duration: int,
    ) -> str:
        scenes = script_data.get("scenes", [])
        if not scenes:
            scenes = [{"scene_number": 1, "on_screen_text": script_data.get("title", "AI Video")}]

        # Generate one AI clip per scene
        ai_clips: List[Optional[str]] = []
        for i, scene in enumerate(scenes):
            print(f"[Runway] Generating clip for scene {i + 1}/{len(scenes)}…")
            prompt = self._build_prompt(scene)
            clip_path = self._generate_clip(prompt, job_id, i + 1)
            ai_clips.append(clip_path)

        # Delegate assembly to MoviePyRenderer (handles looping, text, audio)
        return MoviePyRenderer().render(script_data, audio_path, ai_clips, job_id, total_duration)

    # ── Prompt builder ────────────────────────────────────────────────────────

    @staticmethod
    def _build_prompt(scene: Dict[str, Any]) -> str:
        keywords = scene.get("visual_keywords", [])
        voiceover = scene.get("voiceover", "")
        parts = []
        if keywords:
            parts.append(", ".join(keywords))
        if voiceover:
            parts.append(voiceover[:300])
        base = ". ".join(parts) if parts else "cinematic abstract background"
        return f"Cinematic 4K video: {base}"

    # ── Runway API ────────────────────────────────────────────────────────────

    def _generate_clip(self, prompt: str, job_id: str, scene_num: int) -> Optional[str]:
        """Submit a generation, poll until done, download the clip."""
        try:
            task_id = self._submit_task(prompt)
            print(f"[Runway] Scene {scene_num} task → {task_id}")
            video_url = self._poll_task(task_id)
            out_path = os.path.join(config.OUTPUTS_DIR, f"{job_id}_scene{scene_num}.mp4")
            self._download(video_url, out_path)
            print(f"[Runway] Scene {scene_num} saved → {out_path}")
            return out_path
        except Exception as exc:
            print(f"[Runway] Scene {scene_num} failed ({exc}), using fallback background.")
            return None

    def _submit_task(self, prompt: str) -> str:
        r = requests.post(
            f"{API_BASE}/image_to_video",
            json={
                "model": "gen3a_turbo",
                "prompt_text": prompt[:512],
                "duration": CLIP_DURATION,
                "ratio": "16:9",
                "watermark": False,
            },
            headers=self.headers,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()["id"]

    def _poll_task(self, task_id: str, timeout: int = 600, interval: int = 8) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = requests.get(f"{API_BASE}/tasks/{task_id}", headers=self.headers, timeout=15)
            r.raise_for_status()
            data = r.json()
            status = data.get("status", "")
            print(f"[Runway] Task status: {status}")

            if status == "SUCCEEDED":
                output = data.get("output")
                # output may be a list of URLs or a dict
                if isinstance(output, list) and output:
                    return output[0]
                if isinstance(output, dict):
                    return output.get("video_url") or output.get("url")
                raise RuntimeError(f"Unexpected output format: {output}")

            if status == "FAILED":
                raise RuntimeError(f"Runway task failed: {data.get('error', data)}")

            time.sleep(interval)

        raise RuntimeError(f"Runway task timed out after {timeout}s")

    @staticmethod
    def _download(url: str, dest: str) -> None:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
