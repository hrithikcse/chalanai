"""Local photo checks (no AI): is the photo too dark, blurry or small to trust, and can we clean it up?

Vision models rarely admit that they cannot read a photo. They tend to invent plausible numbers, often ones
that even satisfy qty x price, so the photo itself has to be judged separately.
"""
import io

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from .heavy import one_at_a_time

ANALYSIS_SIDE = 1200
DARK_PAPER = 165  # brightness (0-255) of the brightest 5%; paper in a good photo is above 220
SOFT_EDGES = 0.20  # contrast-normalised edge strength; sharp receipts measure 0.28 and up
SMALL_SIDE = 700
ENHANCED_SIDE = 2000


def _open_gray(content: bytes) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(io.BytesIO(content))).convert("L")


@one_at_a_time
def photo_problems(content: bytes) -> list[str]:
    gray = _open_gray(content)
    problems = ["too small"] if max(gray.size) < SMALL_SIDE else []
    gray.thumbnail((ANALYSIS_SIDE, ANALYSIS_SIDE))
    low, high = np.percentile(np.asarray(gray), [5, 95])
    if high < DARK_PAPER:
        problems.append("dark")
    pixels = np.asarray(gray.filter(ImageFilter.MedianFilter(3)), dtype=np.float32)  # ignore sensor noise
    edges = np.abs(np.diff(pixels, axis=1)) / max(float(high - low), 1.0)
    if high - low > 10 and np.percentile(edges, 99.5) < SOFT_EDGES:
        problems.append("blurry")
    return problems


@one_at_a_time
def enhance(content: bytes) -> bytes:
    """Even out the lighting, enlarge and sharpen. Returns a JPEG."""
    gray = _open_gray(content)
    scale = ENHANCED_SIDE / max(gray.size)
    if scale > 1:
        gray = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.Resampling.LANCZOS)
    gray = gray.filter(ImageFilter.GaussianBlur(1.6))  # calm sensor noise before sharpening
    pixels = np.asarray(gray, dtype=np.float32)
    small = gray.resize((max(1, gray.width // 8), max(1, gray.height // 8)))
    background = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(12)).resize(gray.size)
    flat = np.clip(pixels / np.maximum(np.asarray(background, dtype=np.float32), 1) * 255, 0, 255).astype(np.uint8)
    image = ImageOps.autocontrast(Image.fromarray(flat), cutoff=1)
    image = image.filter(ImageFilter.UnsharpMask(radius=5, percent=110, threshold=6))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=90)
    return out.getvalue()
