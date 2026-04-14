from __future__ import annotations

import re
from typing import Final

DEFAULT_KEY_TOPIC_PATTERN: Final[str] = r"(?i)key\s+topic"


def extract_key_topic_excerpts(text: str, pattern: str) -> list[str]:
    """Return deduplicated excerpts around each KEY TOPIC match."""
    try:
        rx = re.compile(pattern)
    except re.error as e:
        raise ValueError(f"Invalid key topic regex: {e}") from e
    excerpts: list[str] = []
    seen: set[str] = set()
    before, after = 400, 1200
    for m in rx.finditer(text):
        start = max(0, m.start() - before)
        end = min(len(text), m.end() + after)
        chunk = text[start:end].strip()
        if not chunk:
            continue
        key = chunk[:120]
        if key in seen:
            continue
        seen.add(key)
        excerpts.append(chunk)
    return excerpts
