"""Reference-derived canvas geometry; never resize a generated screenshot."""
from __future__ import annotations

from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Any

from PIL import Image, ImageCms

from .fullpage_metrics import load_srgb


@dataclass(frozen=True)
class Canvas:
    source_width: int
    source_height: int
    width: int
    height: int

    @classmethod
    def from_image(cls, path: Path, width: int | None = 375) -> "Canvas":
        with Image.open(path) as image:
            source_width, source_height = image.size
            if image.getexif().get(274, 1) != 1:
                raise ValueError("Normalize image orientation and detection coordinates before running")
        if width is None:
            width = source_width
        if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
            raise ValueError("Canvas width must be a positive integer or null for native size")
        # Integer half-up rounding; the only aspect-ratio error is pixel rounding.
        height = max(1, (2 * source_height * width + source_width) // (2 * source_width))
        return cls(source_width, source_height, width, height)

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    def prompt(self) -> str:
        return (
            f"\n\nTarget canvas (authoritative): {self.width}x{self.height} pixels. "
            "Its aspect ratio comes from the reference screenshot, up to integer-pixel rounding. "
            "All supplied images and detection coordinates are already in this target canvas. "
            "Do not scale detection coordinates a second time. "
            f"The DSL root screen must have style.width={self.width} and style.height={self.height}. "
            "Generate and refine for exactly this viewport; do not substitute a device preset, "
            "stretch the page, crop its contents, or introduce extra safe-area margins. "
            "Use parent-relative offsets for child DSL nodes."
        )

    def check_dsl(self, dsl: Any) -> None:
        style = dsl.get("style", {}) if isinstance(dsl, dict) else {}
        if not isinstance(style, dict) or (style.get("width"), style.get("height")) != self.size:
            raise ValueError(f"DSL_CANVAS_MISMATCH: expected root style {self.width}x{self.height}")

    def check_image(self, path: Path) -> None:
        with Image.open(path) as image:
            if image.size != self.size:
                raise ValueError(f"RENDER_CANVAS_MISMATCH: expected {self.size}, got {image.size}")

    def prepare_image(self, source: Path, destination: Path) -> tuple[int, int]:
        if source.resolve() == destination.resolve():
            raise ValueError("Reference preparation must not overwrite an original image")
        with Image.open(source) as image:
            source_size = image.size
            if image.getexif().get(274, 1) != 1:
                raise ValueError("Normalize annotation orientation before running")
            # Allow one pixel of aspect rounding, but never stretch a crop/other viewport.
            expected_height = image.width * self.source_height / self.source_width
            if abs(image.height - expected_height) > 1:
                raise ValueError(f"ANNOTATION_CANVAS_MISMATCH: {source} has size {image.size}")
        # Convert BEFORE resampling, so generation and evaluation see identical colors.
        # Dataset images without a tag are explicitly treated as sRGB; malformed
        # embedded profiles fail instead of being silently stripped.
        rgb, _ = load_srgb(source, assume_untagged_srgb=True)
        result = rgb if rgb.size == self.size else rgb.resize(self.size, Image.Resampling.LANCZOS)
        destination.parent.mkdir(parents=True, exist_ok=True)
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        result.save(destination, format="PNG", icc_profile=profile)
        return source_size


def scale_detection_coordinates(data: Any, source_size: tuple[int, int], target_size: tuple[int, int]) -> Any:
    """Scale existing grouping/UIED pixel schemas, preserving IDs, text, and originals."""
    sx, sy = target_size[0] / source_size[0], target_size[1] / source_size[1]
    x_keys = {"x", "x1", "x2", "left", "right", "width", "column_min", "column_max"}
    y_keys = {"y", "y1", "y2", "top", "bottom", "height", "row_min", "row_max"}

    def visit(value: Any, key: str = "") -> Any:
        if key == "img_shape":
            if not isinstance(value, list) or len(value) < 2 or tuple(value[:2]) != (source_size[1], source_size[0]):
                raise ValueError("DETECTION_CANVAS_MISMATCH: img_shape differs from annotation image")
            return [target_size[1], target_size[0], *value[2:]]
        if isinstance(value, dict):
            return {k: visit(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [visit(v) for v in value]
        if isinstance(value, Real) and not isinstance(value, bool):
            if key in x_keys:
                return round(value * sx, 6)
            if key in y_keys:
                return round(value * sy, 6)
        return value

    return visit(data)
