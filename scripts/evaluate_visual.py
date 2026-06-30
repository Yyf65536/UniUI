from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Callable, Optional

import numpy as np
from PIL import Image
from skimage import io
from skimage.metrics import structural_similarity as ssim
from skimage.transform import resize
from tqdm import tqdm


ImagePair = tuple[Path, Path]
MetricFn = Callable[[Path, Path], Optional[float]]


def collect_image_pairs(input_dir: Path, output_dir: Path, result_name: str) -> list[ImagePair]:
    pairs: list[ImagePair] = []
    for sample_dir in sorted(output_dir.iterdir(), key=lambda p: p.name):
        if not sample_dir.is_dir():
            continue
        source = input_dir / f"{sample_dir.name}.png"
        result = sample_dir / result_name
        if source.exists() and result.exists():
            pairs.append((source, result))
    return pairs


def clip_metric() -> MetricFn:
    import clip
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, preprocess = clip.load("ViT-L/14@336px", device=device)
    model.eval()

    def score(first: Path, second: Path) -> Optional[float]:
        try:
            image1 = preprocess(Image.open(first).convert("RGB")).unsqueeze(0).to(device)
            image2 = preprocess(Image.open(second).convert("RGB")).unsqueeze(0).to(device)
            with torch.no_grad():
                features1 = model.encode_image(image1)
                features2 = model.encode_image(image2)
            features1 /= features1.norm(dim=-1, keepdim=True)
            features2 /= features2.norm(dim=-1, keepdim=True)
            return float((features1 @ features2.T).item())
        except Exception as exc:
            print(f"CLIP failed for {first}: {exc}")
            return None

    return score


def dino_metric() -> MetricFn:
    import torch
    from transformers import AutoImageProcessor, AutoModel

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    processor = AutoImageProcessor.from_pretrained("facebook/dinov2-base")
    model = AutoModel.from_pretrained("facebook/dinov2-base").to(device)
    model.eval()

    def score(first: Path, second: Path) -> Optional[float]:
        try:
            image1 = Image.open(first).convert("RGB")
            image2 = Image.open(second).convert("RGB")
            with torch.no_grad():
                inputs1 = processor(images=image1, return_tensors="pt").to(device)
                inputs2 = processor(images=image2, return_tensors="pt").to(device)
                features1 = model(**inputs1).last_hidden_state.mean(dim=1)[0]
                features2 = model(**inputs2).last_hidden_state.mean(dim=1)[0]
                return float(((torch.cosine_similarity(features1, features2, dim=0) + 1) / 2).item())
        except Exception as exc:
            print(f"DINO failed for {first}: {exc}")
            return None

    return score


def lpips_metric() -> MetricFn:
    import lpips
    import torch

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    model = lpips.LPIPS(net="alex").to(device)
    model.eval()

    def score(first: Path, second: Path) -> Optional[float]:
        try:
            image1 = Image.open(first).convert("RGB")
            image2 = Image.open(second).convert("RGB")
            target_size = (min(image1.width, image2.width), min(image1.height, image2.height))
            image1 = image1.resize(target_size, Image.Resampling.LANCZOS)
            image2 = image2.resize(target_size, Image.Resampling.LANCZOS)
            tensor1 = torch.tensor(np.array(image1)).permute(2, 0, 1).unsqueeze(0).float() / 255.0
            tensor2 = torch.tensor(np.array(image2)).permute(2, 0, 1).unsqueeze(0).float() / 255.0
            with torch.no_grad():
                return float(model(tensor1.to(device), tensor2.to(device)).item())
        except Exception as exc:
            print(f"LPIPS failed for {first}: {exc}")
            return None

    return score


def ssim_score(first: Path, second: Path) -> Optional[float]:
    try:
        img1 = io.imread(first, as_gray=True)
        img2 = io.imread(second, as_gray=True)
        height = min(img1.shape[0], img2.shape[0])
        width = min(img1.shape[1], img2.shape[1])
        if img1.shape != (height, width):
            img1 = resize(img1, (height, width), anti_aliasing=True, preserve_range=True)
        if img2.shape != (height, width):
            img2 = resize(img2, (height, width), anti_aliasing=True, preserve_range=True)
        data_range = 1.0 if np.issubdtype(img1.dtype, np.floating) else 255.0
        return float(ssim(img1, img2, data_range=data_range))
    except Exception as exc:
        print(f"SSIM failed for {first}: {exc}")
        return None


def write_csv(csv_path: Path, rows: list[dict[str, object]]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    header = ["source", "generated", "clip", "dino", "lpips", "ssim"]
    metric_columns = header[2:]
    average_row: dict[str, object] = {"source": "AVERAGE", "generated": ""}
    for column in metric_columns:
        values = [float(row[column]) for row in rows if row[column] not in ("", None)]
        average_row[column] = float(np.mean(values)) if values else ""
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
        writer.writerow(average_row)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate rendered UI images with CLIP, DINO, LPIPS, and SSIM.")
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--result-name", default="final.png")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--metrics", nargs="+", default=["clip", "dino", "lpips", "ssim"])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    pairs = collect_image_pairs(args.input_dir, args.output_dir, args.result_name)
    print(f"Found {len(pairs)} image pairs")

    metrics: dict[str, MetricFn] = {}
    if "clip" in args.metrics:
        metrics["clip"] = clip_metric()
    if "dino" in args.metrics:
        metrics["dino"] = dino_metric()
    if "lpips" in args.metrics:
        metrics["lpips"] = lpips_metric()
    if "ssim" in args.metrics:
        metrics["ssim"] = ssim_score

    rows: list[dict[str, object]] = []
    for source, generated in tqdm(pairs):
        row: dict[str, object] = {"source": str(source), "generated": str(generated)}
        for name in ["clip", "dino", "lpips", "ssim"]:
            row[name] = metrics[name](source, generated) if name in metrics else ""
        rows.append(row)

    write_csv(args.csv, rows)
    print(f"Saved: {args.csv}")


if __name__ == "__main__":
    main()
