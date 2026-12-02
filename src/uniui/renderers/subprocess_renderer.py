from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .base import RenderResult


@dataclass
class CommandRenderer:
    command_template: list[str]

    def render(self, code_path: Path, output_dir: Path, width: int, height: int, timeout: int = 60) -> RenderResult:
        if output_dir.exists() and any(output_dir.iterdir()):
            raise ValueError("RENDER_OUTPUT_EXISTS: use a fresh directory; never accept a stale PNG")
        output_dir.mkdir(parents=True, exist_ok=True)
        screenshot = output_dir / "rendered.png"
        values = {
            "code": str(code_path),
            "output_dir": str(output_dir),
            "screenshot": str(screenshot),
            "width": str(width),
            "height": str(height),
            "timeout_ms": str(timeout * 1000),
        }
        command = [part.format(**values) for part in self.command_template]
        with (output_dir / "renderer.log").open("w", encoding="utf-8") as log:
            subprocess.run(command, check=True, timeout=timeout + 10, stdout=log, stderr=subprocess.STDOUT)
        if not screenshot.exists():
            screenshots = sorted(output_dir.glob("*.png"))
            if len(screenshots) == 1:
                screenshot = screenshots[0]
            else:
                raise RuntimeError(f"RENDER_OUTPUT_INVALID: expected one PNG, got {len(screenshots)}; see renderer.log")
        return RenderResult(screenshot=screenshot)
