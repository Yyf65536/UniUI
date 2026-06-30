from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PromptLoader:
    root: Path

    def load(self, relative_path: str) -> str:
        path = (self.root / relative_path).resolve()
        root = self.root.resolve()
        if root not in path.parents and path != root:
            raise ValueError(f"Prompt path escapes prompt root: {relative_path}")
        return path.read_text(encoding="utf-8")

    def render(self, relative_path: str, **values: object) -> str:
        text = self.load(relative_path)
        return text.format(**{key: str(value) for key, value in values.items()})
