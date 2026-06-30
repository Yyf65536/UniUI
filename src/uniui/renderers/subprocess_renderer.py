from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .base import RenderResult


@dataclass
class CommandRenderer:
    command_template: list[str]

    def render(self, code_path: Path, output_dir: Path, width: int, height: int, timeout: int = 60) -> RenderResult:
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
        subprocess.run(command, check=True, timeout=timeout + 10)
        if not screenshot.exists():
            screenshots = sorted(output_dir.glob("*.png"))
            if screenshots:
                screenshot = screenshots[0]
        return RenderResult(screenshot=screenshot)
