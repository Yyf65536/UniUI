from __future__ import annotations

from pathlib import Path

import torch
from PIL import Image


class ClipScorer:
    def __init__(self, model_name: str = "ViT-L/14@336px") -> None:
        import clip

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model, self.preprocess = clip.load(model_name, device=self.device)
        self.model.eval()

    def score(self, first: Path, second: Path) -> float:
        image1 = self.preprocess(Image.open(first).convert("RGB")).unsqueeze(0).to(self.device)
        image2 = self.preprocess(Image.open(second).convert("RGB")).unsqueeze(0).to(self.device)
        with torch.no_grad():
            features1 = self.model.encode_image(image1)
            features2 = self.model.encode_image(image2)
        features1 /= features1.norm(dim=-1, keepdim=True)
        features2 /= features2.norm(dim=-1, keepdim=True)
        return float((features1 @ features2.T).item())
