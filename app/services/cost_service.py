"""
cost_service.py — Estimates the cost of producing one video.
All values are approximate retail prices as of 2025. Swap in real
metered figures as you scale.
"""

from typing import Dict


class CostService:
    # Per-video cost breakdown
    GEMINI_COST = 0.001       # Gemini 1.5 Flash — negligible for one call
    ELEVENLABS_COST = 0.22    # ~1,000 chars at $0.22 / 1k chars
    INFRA_COST = 0.017        # Local compute / Lambda / S3 estimate
    RENDER_COST_LOW = 6.40    # Creatomate / Shotstack entry tier
    RENDER_COST_HIGH = 12.80  # Higher-quality render tier

    @classmethod
    def estimate_cost(cls, duration: int) -> Dict:
        """Return a cost breakdown dict including low and high totals."""
        total_low = (
            cls.GEMINI_COST
            + cls.ELEVENLABS_COST
            + cls.INFRA_COST
            + cls.RENDER_COST_LOW
        )
        total_high = (
            cls.GEMINI_COST
            + cls.ELEVENLABS_COST
            + cls.INFRA_COST
            + cls.RENDER_COST_HIGH
        )
        return {
            "gemini": cls.GEMINI_COST,
            "elevenlabs": cls.ELEVENLABS_COST,
            "infrastructure": cls.INFRA_COST,
            "render_low": cls.RENDER_COST_LOW,
            "render_high": cls.RENDER_COST_HIGH,
            "total_low": round(total_low, 3),
            "total_high": round(total_high, 3),
        }
