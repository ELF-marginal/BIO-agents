from __future__ import annotations

from pathlib import Path


def append_debug_prompt(base_prompt: str, append_path: Path | None) -> str:
    if append_path is None or not append_path.exists():
        return base_prompt
    append_text = append_path.read_text(encoding="utf-8").strip()
    if not append_text:
        return base_prompt
    return f"{base_prompt.rstrip()}\n\n{append_text}"
