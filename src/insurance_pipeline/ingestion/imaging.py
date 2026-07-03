"""Optional image inspection. Pillow is used opportunistically and is not required."""
from __future__ import annotations

from pathlib import Path
from typing import Optional


def image_size(path: Path) -> tuple[Optional[int], Optional[int]]:
    """Return (width, height) via Pillow, or (None, None) if unavailable.

    Kept dependency-free by default: if Pillow is not installed or the file can't
    be read, we degrade gracefully to unknown dimensions rather than raising.
    """
    try:
        from PIL import Image  # optional dependency (the `images` extra)

        with Image.open(path) as im:
            return im.width, im.height
    except Exception:
        return None, None
