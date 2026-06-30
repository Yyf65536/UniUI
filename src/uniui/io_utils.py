from __future__ import annotations

import base64
import json
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from PIL import Image


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def encode_image(
    image_path: Path,
    resize: Optional[tuple[int, int]] = None,
    crop: Optional[Sequence[int]] = None,
) -> str:
    with Image.open(image_path) as image:
        image = image.convert("RGBA")
        if resize:
            image = image.resize(resize, Image.Resampling.LANCZOS)
        if crop:
            image = image.crop(tuple(crop))

        buffer = BytesIO()
        image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def is_image_file(path: Path) -> bool:
    return path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}


def collect_images(path: Path) -> list[Path]:
    if path.is_file() and is_image_file(path):
        return [path]
    return sorted(p for p in path.iterdir() if p.is_file() and is_image_file(p))


def safe_sample_id(path_or_id: str | Path) -> str:
    return Path(str(path_or_id)).stem.replace(" ", "_")


def stringify_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)
