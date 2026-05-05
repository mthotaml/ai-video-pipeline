"""
shotstack_renderer.py — Cloud video rendering via Shotstack API.

Workflow:
  1. Fetch Pexels video URLs per scene (no local download needed)
  2. Build a Shotstack timeline with video clips + text overlays
  3. Submit render job, poll until done
  4. Download finished MP4
  5. Mux local audio in using FFmpeg (Shotstack can't access localhost files)
"""

import os
import time
from typing import Any, Dict, List, Optional

import requests

from ..config import config
from .renderer_service import BaseRenderer, FPS

# Fallback solid-colour images (one per scene) when Pexels has no result.
# placehold.co generates real PNGs Shotstack can fetch.
_FALLBACK_COLORS = ["1e3ca0", "781e8c", "147850", "a03214", "145a8c"]

_PEXELS_VIDEO_URL = "https://api.pexels.com/videos/search"


class ShotstackRenderer(BaseRenderer):
    """Renders video in the cloud via Shotstack's timeline API."""

    def __init__(self):
        env = config.SHOTSTACK_ENV  # "stage" or "v1" (production)
        self.base_url = f"https://api.shotstack.io/edit/{env}"
        self.headers = {
            "x-api-key": config.SHOTSTACK_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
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

        scene_duration = total_duration / len(scenes)

        # Fetch Pexels video URLs (cloud URLs, no local download)
        print("[Shotstack] Fetching Pexels video URLs…")
        pexels_urls = self._fetch_pexels_urls(scenes)

        # Build and submit
        payload = self._build_payload(scenes, pexels_urls, scene_duration)
        print("[Shotstack] Submitting render job…")
        render_id = self._submit_render(payload)
        print(f"[Shotstack] Render queued → {render_id}")

        # Poll until done
        video_url = self._poll_render(render_id)

        # Download rendered video
        output_path = os.path.join(config.OUTPUTS_DIR, f"{job_id}_video.mp4")
        self._download_file(video_url, output_path)
        print(f"[Shotstack] Downloaded → {output_path}")

        # Mux local audio in with FFmpeg (Shotstack can't reach localhost)
        if audio_path and os.path.exists(audio_path):
            self._mux_audio(output_path, audio_path)
            print(f"[Shotstack] Audio muxed in.")

        return output_path

    # ── Pexels URL fetch ──────────────────────────────────────────────────────

    def _fetch_pexels_urls(self, scenes: list) -> List[Optional[str]]:
        if not config.has_pexels():
            return [None] * len(scenes)
        return [self._pexels_video_url(scene.get("visual_keywords", [])[:2]) for scene in scenes]

    def _pexels_video_url(self, keywords: list) -> Optional[str]:
        query = " ".join(keywords) if keywords else "nature"
        try:
            r = requests.get(
                _PEXELS_VIDEO_URL,
                headers={"Authorization": config.PEXELS_API_KEY},
                params={"query": query, "per_page": 5, "size": "medium"},
                timeout=15,
            )
            r.raise_for_status()
            for video in r.json().get("videos", []):
                for vf in video.get("video_files", []):
                    if vf.get("quality") in ("hd", "sd") and vf.get("link"):
                        return vf["link"]
        except Exception as exc:
            print(f"[Shotstack] Pexels fetch failed for '{query}': {exc}")
        return None

    # ── Timeline builder ──────────────────────────────────────────────────────

    def _build_payload(
        self, scenes: list, pexels_urls: list, scene_duration: float
    ) -> Dict[str, Any]:
        video_clips: list = []
        title_clips: list = []

        for i, scene in enumerate(scenes):
            start = round(i * scene_duration, 3)
            length = round(scene_duration, 3)
            pexels_url = pexels_urls[i] if i < len(pexels_urls) else None
            text = scene.get("on_screen_text", "")

            # Background: Pexels video or solid-colour fallback image
            if pexels_url:
                bg_asset: Dict[str, Any] = {"type": "video", "src": pexels_url, "volume": 0}
            else:
                color = _FALLBACK_COLORS[i % len(_FALLBACK_COLORS)]
                bg_asset = {"type": "image", "src": f"https://placehold.co/1280x720/{color}/ffffff.png"}

            video_clips.append({
                "asset": bg_asset,
                "start": start,
                "length": length,
                "fit": "cover",
                "transition": {"in": "fade", "out": "fade"},
            })

            # Text caption overlay
            if text:
                title_clips.append({
                    "asset": {
                        "type": "title",
                        "text": text,
                        "style": "minimal",
                        "color": "#ffffff",
                        "size": "medium",
                        "background": "#000000",
                        "position": "bottom",
                    },
                    "start": start,
                    "length": length,
                    "position": "bottom",
                    "transition": {"in": "fade", "out": "fade"},
                })

        tracks = []
        if title_clips:
            tracks.append({"clips": title_clips})
        tracks.append({"clips": video_clips})

        return {
            "timeline": {"tracks": tracks},
            "output": {"format": "mp4", "resolution": "hd", "fps": FPS},
        }

    # ── API calls ─────────────────────────────────────────────────────────────

    def _submit_render(self, payload: dict) -> str:
        r = requests.post(
            f"{self.base_url}/render",
            json=payload,
            headers=self.headers,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()["response"]["id"]

    def _poll_render(self, render_id: str, timeout: int = 600, interval: int = 10) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = requests.get(
                f"{self.base_url}/render/{render_id}",
                headers=self.headers,
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()["response"]
            status = data["status"]
            print(f"[Shotstack] Status: {status}")

            if status == "done":
                return data["url"]
            if status == "failed":
                raise RuntimeError(f"Shotstack render failed: {data}")

            time.sleep(interval)

        raise RuntimeError(f"Shotstack render timed out after {timeout}s")

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _download_file(url: str, dest: str) -> None:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)

    @staticmethod
    def _mux_audio(video_path: str, audio_path: str) -> None:
        import imageio_ffmpeg
        import subprocess

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        temp = video_path.replace(".mp4", "_muxed.mp4")
        subprocess.run(
            [ffmpeg, "-i", video_path, "-i", audio_path,
             "-c:v", "copy", "-c:a", "aac", "-shortest", "-y", temp],
            check=True,
            capture_output=True,
        )
        os.replace(temp, video_path)
