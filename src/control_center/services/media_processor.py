from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageEnhance


def prepare_image_variant(
    src_path: Path,
    dst_path: Path,
    brightness_factor: float = 0.99,
    resize_delta_px: int = 1,
) -> Path:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as image:
        image = image.convert("RGB")

        enhancer = ImageEnhance.Brightness(image)
        image = enhancer.enhance(brightness_factor)

        delta_w = random.randint(-resize_delta_px, resize_delta_px)
        delta_h = random.randint(-resize_delta_px, resize_delta_px)
        w, h = image.size
        new_w = max(16, w + delta_w)
        new_h = max(16, h + delta_h)
        image = image.resize((new_w, new_h))

        # Re-save without EXIF metadata.
        image.save(dst_path, quality=95, optimize=True)
    return dst_path
