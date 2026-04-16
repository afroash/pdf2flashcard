from __future__ import annotations

import json
import re
from typing import Any

import anthropic

# Retired Oct 2025: claude-3-5-sonnet-20241022. Use a current dated id from https://docs.claude.com/en/docs/about-claude/models
DEFAULT_MODEL = "claude-sonnet-4-5-20250929"
MAX_CHAPTER_CHARS = 200_000


def _strip_json_fence(text: str) -> str:
    """Strip JSON fence from text."""
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", t, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return t


def _normalize_card(obj: Any) -> dict[str, Any] | None:
    """Normalize a card object to a dictionary with front, back, and tags."""
    if not isinstance(obj, dict):
        return None
    front = obj.get("front")
    back = obj.get("back")
    if not isinstance(front, str) or not isinstance(back, str):
        return None
    front, back = front.strip(), back.strip()
    if not front or not back:
        return None
    tags = obj.get("tags")
    if tags is None:
        tags = []
    if not isinstance(tags, list):
        tags = []
    tags = [str(t) for t in tags if str(t).strip()]
    return {"front": front, "back": back, "tags": tags}


def dedupe_cards(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate cards based on front and back content."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for c in cards:
        k = (c["front"].lower(), c["back"].lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(c)
    return out


def generate_flashcards(
    *,
    api_key: str,
    model: str,
    chapter_text: str,
    key_topic_excerpts: list[str],
    chapter_label: str,
    pdf_basename: str,
) -> list[dict[str, Any]]:
    """Generate flashcards using the Anthropic API."""
    truncated = False
    if len(chapter_text) > MAX_CHAPTER_CHARS:
        chapter_text = (
            chapter_text[: MAX_CHAPTER_CHARS // 2]
            + "\n\n[... middle truncated for model context ...]\n\n"
            + chapter_text[-MAX_CHAPTER_CHARS // 2 :]
        )
        truncated = True

    key_block = (
        "\n\n".join(f"--- KEY TOPIC excerpt {i + 1} ---\n{e}" for i, e in enumerate(key_topic_excerpts))
        if key_topic_excerpts
        else "(No KEY TOPIC callouts matched the pattern in this chapter.)"
    )

    user = f"""You are helping with Cisco CCNP-style certification study.

Source PDF file name: {pdf_basename}
Chapter context label: {chapter_label}

Instructions:
- Produce clear, concise flashcards: term/definition, compare/contrast, "when to use", protocols/ports, troubleshooting cues as appropriate.
- If KEY TOPIC excerpts were provided, ensure **each** excerpt is reflected in at least one card (its idea should appear in the front and/or back).
- Avoid verbatim copying of long book paragraphs; paraphrase into exam-ready recall.
{"- NOTE: Chapter text was truncated for length; prefer cards from visible portions and KEY TOPICS." if truncated else ""}

=== KEY TOPIC excerpts (high priority) ===
{key_block}

=== Chapter text ===
{chapter_text}
"""

    system = """You output only valid JSON (no markdown fences, no commentary): a JSON array of objects.
Each object must have:
- "front": string (question or prompt)
- "back": string (answer)
- "tags": optional array of short strings (e.g. ["routing", "OSPF"])

Aim for thorough but readable coverage; typical output is 15–60 cards depending on chapter density."""

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=model,
        max_tokens=8192,
        temperature=0.25,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text_parts: list[str] = []
    for block in msg.content:
        if block.type == "text":
            text_parts.append(block.text)
    raw = "".join(text_parts)
    payload = _strip_json_fence(raw)
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"Model did not return valid JSON. First 500 chars:\n{payload[:500]!r}\nError: {e}"
        ) from e
    if not isinstance(data, list):
        raise RuntimeError("Expected a JSON array of flashcard objects.")
    cards: list[dict[str, Any]] = []
    for item in data:
        norm = _normalize_card(item)
        if norm:
            cards.append(norm)
    return dedupe_cards(cards)
