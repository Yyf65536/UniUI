from __future__ import annotations

import argparse
import shlex
import subprocess
from pathlib import Path


def collect_images(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    suffixes = {".png", ".jpg", ".jpeg", ".webp"}
    return sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in suffixes)


def format_command(template: str, image: Path, output_dir: Path) -> list[str]:
    values = {
        "image": str(image),
        "output_dir": str(output_dir),
        "sample_id": image.stem,
    }
    return shlex.split(template.format(**values))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch-call an external grouping/UIED preprocessing tool.")
    parser.add_argument("--images", type=Path, required=True, help="Image file or directory of screenshots.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory where the external tool writes outputs.")
    parser.add_argument(
        "--command",
        required=True,
        help="Command template with placeholders: {image}, {output_dir}, {sample_id}.",
    )
    parser.add_argument("--skip-existing", action="store_true", help="Skip a sample if output_dir/sample_id exists.")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing them.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    images = collect_images(args.images)
    print(f"Found {len(images)} image(s)")

    for image in images:
        sample_marker = args.output_dir / image.stem
        if args.skip_existing and sample_marker.exists():
            print(f"Skip existing sample: {image.stem}")
            continue

        command = format_command(args.command, image, args.output_dir)
        print(" ".join(command))
        if not args.dry_run:
            subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
