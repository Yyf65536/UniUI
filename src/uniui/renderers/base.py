from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class RenderResult:
    screenshot: Path


class Renderer(Protocol):
    def render(self, code_path: Path, output_dir: Path, width: int, height: int, timeout: int = 60) -> RenderResult:
        ...
