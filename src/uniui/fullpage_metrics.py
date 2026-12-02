"""Explicit full-frame metric utilities. Does not change historical scorers."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms


CLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
CLIP_STD = (0.26862954, 0.26130258, 0.27577711)
CLIP_MODES = ("center", "letterbox", "stretch")


def load_srgb(path: Path, *, assume_untagged_srgb: bool = False) -> tuple[Image.Image, dict]:
    """Convert an embedded ICC profile before any resampling; never just strip it."""
    with Image.open(path) as source:
        if source.getexif().get(274, 1) != 1:
            raise ValueError("ORIENTATION_MISMATCH: normalize orientation before evaluation")
        profile = source.info.get("icc_profile")
        if not profile and not assume_untagged_srgb:
            raise ValueError("UNKNOWN_COLOR_PROFILE: explicitly document the sRGB assumption")
        alpha = source.convert("RGBA").getchannel("A") if source.mode in ("RGBA", "LA") or "transparency" in source.info else None
        rgb = source.convert("RGB")
        if profile:
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                           ImageCms.createProfile("sRGB"), renderingIntent=1,
                                           outputMode="RGB", flags=0)
        if alpha is not None:
            background = Image.new("RGB", rgb.size, "white")
            background.paste(rgb, mask=alpha)
            rgb = background
        return rgb.copy(), {
            "path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "original_size": list(source.size), "original_mode": source.mode,
            "source_icc_sha256": hashlib.sha256(profile).hexdigest() if profile else None,
            "color_policy": "embedded_icc_to_srgb_relative_colorimetric" if profile else "explicit_untagged_srgb_assumption",
            "alpha_policy": "composite_white_after_color_conversion" if alpha is not None else "opaque",
        }


def canonical_reference(image: Image.Image, width: int = 375) -> Image.Image:
    if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
        raise ValueError("Reference width must be a positive integer")
    height = max(1, (2 * image.height * width + image.width) // (2 * image.width))
    size = width, height
    return image.copy() if image.size == size else image.resize(size, Image.Resampling.LANCZOS)


def require_same_canvas(first: Image.Image, second: Image.Image) -> None:
    if first.size != second.size:
        raise ValueError(f"CANVAS_MISMATCH: reference {first.size}, candidate {second.size}")
    if first.mode != "RGB" or second.mode != "RGB":
        raise ValueError("Metrics require explicitly color-normalized RGB inputs")


def clip_view(image: Image.Image, mode: str, size: int = 336) -> Image.Image:
    if image.mode != "RGB":
        raise ValueError("CLIP view requires an RGB image")
    if mode == "center":
        # Keep the actual official implementation, including resize/crop rounding.
        from torchvision.transforms import CenterCrop, InterpolationMode, Resize
        return CenterCrop(size)(Resize(size, interpolation=InterpolationMode.BICUBIC)(image))
    if mode == "stretch":
        return image.resize((size, size), Image.Resampling.BICUBIC)
    if mode == "letterbox":
        scale = size / max(image.size)
        content_size = tuple(max(1, min(size, round(axis * scale))) for axis in image.size)
        content = image.resize(content_size, Image.Resampling.BICUBIC)
        frame = Image.new("RGB", (size, size), "white")
        frame.paste(content, ((size - content.width) // 2, (size - content.height) // 2))
        return frame
    raise ValueError(f"Unknown CLIP preprocessing mode: {mode}")


def fullframe_ssim(first: Image.Image, second: Image.Image) -> dict[str, float]:
    from skimage.color import rgb2gray
    from skimage.metrics import structural_similarity
    require_same_canvas(first, second)
    if min(first.size) < 7:
        raise ValueError("SSIM requires both dimensions >= 7 for the frozen 7-pixel window")
    a, b = np.asarray(first), np.asarray(second)
    return {
        "ssim_gray_fullframe_v1": float(structural_similarity(rgb2gray(a), rgb2gray(b), data_range=1.0)),
        "ssim_rgb_fullframe_v1": float(structural_similarity(a, b, data_range=255, channel_axis=-1)),
    }


class FullpageClip:
    def __init__(self, cache_dir: Path, device: str = "cpu") -> None:
        import clip
        import torch
        self.torch = torch
        self.device = device
        self.model, self.official_preprocess = clip.load("ViT-L/14@336px", device=device, jit=False,
                                                        download_root=str(cache_dir))
        self.model.float().eval()
        self.features: dict[str, np.ndarray] = {}

    def tensor(self, view: Image.Image):
        torch = self.torch
        pixels = torch.from_numpy(np.array(view, dtype=np.uint8)).permute(2, 0, 1).float().div(255)
        mean = torch.tensor(CLIP_MEAN).view(3, 1, 1)
        std = torch.tensor(CLIP_STD).view(3, 1, 1)
        return (pixels - mean) / std

    def embedding(self, image: Image.Image, mode: str) -> np.ndarray:
        view = clip_view(image, mode)
        key = hashlib.sha256(view.tobytes()).hexdigest()
        if key not in self.features:
            tensor = self.tensor(view).unsqueeze(0).to(self.device)
            with self.torch.inference_mode():
                feature = self.model.encode_image(tensor).float()
                feature = feature / feature.norm(dim=-1, keepdim=True)
            self.features[key] = feature[0].cpu().numpy()
        return self.features[key]

    def score(self, first: Image.Image, second: Image.Image) -> dict[str, float]:
        require_same_canvas(first, second)
        return {f"clip_{mode}_canonical_v1": float(np.dot(self.embedding(first, mode), self.embedding(second, mode)))
                for mode in CLIP_MODES}
