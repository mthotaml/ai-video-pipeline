"""
renderer_service.py — Video rendering abstraction.

The BaseRenderer interface is the swap point: replace MoviePyRenderer with
CreatomateRenderer, ShotstackRenderer, or RunwayRenderer without touching
any other file — just change RENDERER= in .env.

Current implementation: MoviePy (local, no cloud cost).
"""

import math
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from ..config import config

VIDEO_W = 1280
VIDEO_H = 720
FPS = 24

# Background colors used when no Pexels media is available (mock mode).
# Bright enough to be clearly visible in any video player.
_SCENE_COLORS = [
    (30,  60, 160),  # vivid blue
    (120,  30, 140), # vivid purple
    (20, 120,  80),  # vivid teal
    (160,  50,  20), # vivid orange-red
    (20,  90, 140),  # vivid sky blue
]


# ── Abstract interface ────────────────────────────────────────────────────────

class BaseRenderer(ABC):
    """
    Implement this class to swap in any cloud rendering provider.

    Methods you must implement:
        render(script_data, audio_path, media_files, job_id, total_duration) -> str
            Returns the local path to the finished MP4 file.
    """

    @abstractmethod
    def render(
        self,
        script_data: Dict[str, Any],
        audio_path: Optional[str],
        media_files: List[Optional[str]],
        job_id: str,
        total_duration: int,
    ) -> str:
        ...


# ── MoviePy implementation ────────────────────────────────────────────────────

class MoviePyRenderer(BaseRenderer):
    """
    Renders video locally using MoviePy + Pillow.
    Requires: moviepy, Pillow, numpy, imageio-ffmpeg
    """

    def render(
        self,
        script_data: Dict[str, Any],
        audio_path: Optional[str],
        media_files: List[Optional[str]],
        job_id: str,
        total_duration: int,
    ) -> str:
        try:
            from moviepy.editor import (  # type: ignore
                AudioFileClip,
                ColorClip,
                CompositeVideoClip,
                ImageClip,
                VideoFileClip,
                concatenate_videoclips,
            )
        except ImportError as exc:
            raise RuntimeError(
                "MoviePy is not installed. Run: pip install moviepy>=1.0.3"
            ) from exc

        scenes = script_data.get("scenes", [])
        if not scenes:
            scenes = [{"scene_number": 1, "on_screen_text": script_data.get("title", "AI Video")}]

        scene_duration = total_duration / len(scenes)
        clips = []

        for i, scene in enumerate(scenes):
            media_path = media_files[i] if i < len(media_files) else None
            on_screen_text = scene.get("on_screen_text", "")

            bg = self._make_background(media_path, scene_duration, i, VideoFileClip, ImageClip, ColorClip)

            if on_screen_text:
                overlay = self._make_text_overlay(on_screen_text, scene_duration)
                clip = CompositeVideoClip([bg, overlay], size=(VIDEO_W, VIDEO_H))
            else:
                clip = bg

            clips.append(clip)

        final = concatenate_videoclips(clips, method="compose")

        # Attach voiceover if available
        if audio_path and os.path.exists(audio_path):
            try:
                audio = AudioFileClip(audio_path)
                if audio.duration > final.duration:
                    audio = audio.subclip(0, final.duration)
                final = final.set_audio(audio)
            except Exception as exc:
                print(f"[Renderer] Could not attach audio: {exc}")

        output_path = os.path.join(config.OUTPUTS_DIR, f"{job_id}_video.mp4")

        import imageio_ffmpeg
        try:
            final.write_videofile(
                output_path,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                ffmpeg_params=["-preset", "fast", "-crf", "25"],
                write_logfile=False,
                verbose=False,
                logger=None,
            )
        except Exception as exc:
            print(f"[Renderer] write_videofile error (trying fallback): {exc}")
            final.write_videofile(
                output_path,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                verbose=False,
                logger=None,
            )

        # Release resources
        for c in clips:
            try:
                c.close()
            except Exception:
                pass
        final.close()

        print(f"[Renderer] Video exported → {output_path}")
        return output_path

    # ── Background helpers ────────────────────────────────────────────────────

    def _make_background(self, media_path, duration, scene_index, VideoFileClip, ImageClip, ColorClip):
        """Return a (VIDEO_W x VIDEO_H) clip of `duration` seconds."""

        if media_path and os.path.exists(media_path):
            try:
                if media_path.lower().endswith((".mp4", ".mov", ".avi", ".webm")):
                    clip = VideoFileClip(media_path).without_audio()
                    # Loop if shorter than the target duration
                    if clip.duration < duration:
                        repeats = math.ceil(duration / clip.duration)
                        from moviepy.editor import concatenate_videoclips  # type: ignore
                        clip = concatenate_videoclips([clip] * repeats)
                    clip = clip.subclip(0, duration)
                else:
                    # Image
                    clip = ImageClip(media_path).set_duration(duration)

                clip = clip.resize((VIDEO_W, VIDEO_H))
                return clip

            except Exception as exc:
                print(f"[Renderer] Media load failed ({exc}), using fallback background.")

        # Fallback: gradient-ish solid color
        color = _SCENE_COLORS[scene_index % len(_SCENE_COLORS)]
        return ColorClip(size=(VIDEO_W, VIDEO_H), color=color).set_duration(duration)

    # ── Text overlay ──────────────────────────────────────────────────────────

    def _make_text_overlay(self, text: str, duration: float):
        """
        Renders `text` as a semi-transparent caption bar using Pillow,
        then wraps it in a MoviePy ImageClip.  No ImageMagick required.
        """
        try:
            import numpy as np
            from moviepy.editor import ImageClip  # type: ignore
            from PIL import Image, ImageDraw, ImageFont

            img = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            font = self._load_font(48)

            # Wrap long text
            lines = self._wrap_text(text, font, draw, max_width=VIDEO_W - 80)
            line_h = 48 + 8  # font size + line gap
            block_h = line_h * len(lines)

            # Position: centred horizontally, 80 px from bottom
            y_start = VIDEO_H - block_h - 80

            # Semi-transparent pill background
            pad = 20
            bbox_w = max(draw.textlength(l, font=font) for l in lines) + pad * 2
            x_bg = (VIDEO_W - bbox_w) // 2
            draw.rounded_rectangle(
                [x_bg, y_start - pad // 2, x_bg + bbox_w, y_start + block_h + pad // 2],
                radius=12,
                fill=(0, 0, 0, 180),
            )

            for i, line in enumerate(lines):
                line_w = draw.textlength(line, font=font)
                x = (VIDEO_W - line_w) // 2
                y = y_start + i * line_h
                # Shadow
                draw.text((x + 2, y + 2), line, font=font, fill=(0, 0, 0, 200))
                # White text
                draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))

            arr = np.array(img)
            return ImageClip(arr, ismask=False).set_duration(duration)

        except Exception as exc:
            print(f"[Renderer] Text overlay failed ({exc}), skipping captions.")
            from moviepy.editor import ColorClip  # type: ignore
            return ColorClip(size=(VIDEO_W, VIDEO_H), color=(0, 0, 0)).set_opacity(0).set_duration(duration)

    @staticmethod
    def _load_font(size: int):
        """Try common system font paths; fall back to PIL default."""
        from PIL import ImageFont

        candidates = [
            "/System/Library/Fonts/Helvetica.ttc",         # macOS
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",  # Linux
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",                # Windows
            "C:/Windows/Fonts/arial.ttf",
        ]
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    @staticmethod
    def _wrap_text(text: str, font, draw, max_width: int) -> List[str]:
        """Break `text` into lines that fit within `max_width` pixels."""
        words = text.split()
        lines, current = [], ""
        for word in words:
            test = f"{current} {word}".strip()
            if draw.textlength(test, font=font) <= max_width:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [text]


# ── Factory ───────────────────────────────────────────────────────────────────

def get_renderer() -> BaseRenderer:
    """
    Returns the renderer configured by RENDERER= in .env.
    Extend this function to support Creatomate, Shotstack, Runway, etc.
    """
    renderer_type = config.RENDERER.lower()

    if renderer_type == "moviepy":
        return MoviePyRenderer()

    # ── Future renderers (uncomment and implement as needed) ──────────────────
    # elif renderer_type == "creatomate":
    #     from .creatomate_renderer import CreatomateRenderer
    #     return CreatomateRenderer()
    # elif renderer_type == "shotstack":
    #     from .shotstack_renderer import ShotstackRenderer
    #     return ShotstackRenderer()

    # Default fallback
    return MoviePyRenderer()
