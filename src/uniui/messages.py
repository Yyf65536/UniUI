from __future__ import annotations

from typing import Any


def one_image_message(prompt: str, image_base64: str) -> list[dict[str, Any]]:
    return [
        {
            "role": "user",
            "content": [
                {"image": f"data:image/png;base64,{image_base64}"},
                {"text": prompt},
            ],
        }
    ]


def two_image_message(prompt: str, first_image_base64: str, second_image_base64: str) -> list[dict[str, Any]]:
    return [
        {
            "role": "user",
            "content": [
                {"image": f"data:image/png;base64,{first_image_base64}"},
                {"image": f"data:image/png;base64,{second_image_base64}"},
                {"text": prompt},
            ],
        }
    ]


def text_message(prompt: str) -> list[dict[str, Any]]:
    return [{"role": "user", "content": [{"text": prompt}]}]
