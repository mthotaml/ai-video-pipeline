"""
pexels_service.py — Downloads stock video clips (or photos as fallback) from
the Pexels API for each scene's visual keywords.

If PEXELS_API_KEY is missing or MOCK_MODE=true, every scene returns None
and the renderer uses its built-in gradient backgrounds instead.
"""

import os
from typing import Any, Dict, List, Optional

import requests

from ..config import config


class PexelsService:
    PHOTO_URL = "https://api.pexels.com/v1/search"
    VIDEO_URL = "https://api.pexels.com/videos/search"

    def fetch_media(
        self, scenes: List[Dict[str, Any]], job_id: str
    ) -> List[Optional[str]]:
        """
        For each scene, download a short video clip or image.
        Returns a list of local file paths (or None when nothing was found).
        """
        return [
            self._media_for_scene(scene, job_id, i + 1)
            for i, scene in enumerate(scenes)
        ]

    def _media_for_scene(
        self, scene: Dict[str, Any], job_id: str, scene_num: int
    ) -> Optional[str]:
        if not config.has_pexels():
            print(f"[Pexels] No API key — using default background for scene {scene_num}.")
            return None

        query = " ".join(scene.get("visual_keywords", ["nature"])[:2])

        # Prefer video; fall back to image
        path = self._download_video(query, job_id, scene_num)
        if path:
            return path
        return self._download_image(query, job_id, scene_num)

    # ── Video download ────────────────────────────────────────────────────────

    def _download_video(
        self, query: str, job_id: str, scene_num: int
    ) -> Optional[str]:
        try:
            headers = {"Authorization": config.PEXELS_API_KEY}
            params = {"query": query, "per_page": 5, "size": "medium"}
            r = requests.get(self.VIDEO_URL, headers=headers, params=params, timeout=15)
            r.raise_for_status()

            videos = r.json().get("videos", [])
            if not videos:
                return None

            # Pick the first video with an HD or SD file
            chosen_url = None
            for video in videos:
                for vf in video.get("video_files", []):
                    if vf.get("quality") in ("hd", "sd") and vf.get("link"):
                        chosen_url = vf["link"]
                        break
                if chosen_url:
                    break

            if not chosen_url:
                return None

            out = os.path.join(config.OUTPUTS_DIR, f"{job_id}_scene{scene_num}.mp4")
            self._stream_to_file(chosen_url, out)
            print(f"[Pexels] Downloaded video for scene {scene_num}: {query}")
            return out

        except Exception as exc:
            print(f"[Pexels] Video download failed for '{query}': {exc}")
            return None

    # ── Image download ────────────────────────────────────────────────────────

    def _download_image(
        self, query: str, job_id: str, scene_num: int
    ) -> Optional[str]:
        try:
            headers = {"Authorization": config.PEXELS_API_KEY}
            params = {"query": query, "per_page": 3, "orientation": "landscape"}
            r = requests.get(self.PHOTO_URL, headers=headers, params=params, timeout=15)
            r.raise_for_status()

            photos = r.json().get("photos", [])
            if not photos:
                return None

            img_url = photos[0]["src"]["large"]
            out = os.path.join(config.OUTPUTS_DIR, f"{job_id}_scene{scene_num}.jpg")
            self._stream_to_file(img_url, out)
            print(f"[Pexels] Downloaded image for scene {scene_num}: {query}")
            return out

        except Exception as exc:
            print(f"[Pexels] Image download failed for '{query}': {exc}")
            return None

    # ── Helper ────────────────────────────────────────────────────────────────

    @staticmethod
    def _stream_to_file(url: str, dest: str) -> None:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
