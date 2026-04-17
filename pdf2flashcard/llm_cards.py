from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import anthropic

from pdf2flashcard.pdf_figures import FigureAsset, is_safe_deck_image_path

# Retired Oct 2025: claude-3-5-sonnet-20241022. Use a current dated id from https://docs.claude.com/en/docs/about-claude/models
DEFAULT_MODEL = "claude-sonnet-4-5-20250929"
MAX_CHAPTER_CHARS = 200_000


def _strip_json_fence(text: str) -> str:
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", t, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return t


def _normalize_inline_list_back(back: str) -> str:
    """Split inline numbered/bulleted list items onto separate lines for consistent HTML/Anki rendering.

    Only touches lines that already look like a list (trimmed line starts with ``N. `` or ``- `` / ``* ``)
    and contain another list marker later on the same line. Fenced ``` blocks are left unchanged.
    """
    lines_out: list[str] = []
    in_fence = False
    for line in back.replace("\r\n", "\n").split("\n"):
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            lines_out.append(line)
            continue
        if in_fence:
            lines_out.append(line)
            continue
        t = line.strip()
        if re.match(r"^\d+\.\s+", t) and re.search(r"(?<=\S)\s+(?=\d+\.\s+)", line):
            expanded = re.sub(r"(?<=\S)\s+(?=\d+\.\s+)", "\n", line)
            lines_out.extend(expanded.split("\n"))
        elif re.match(r"^[-*]\s+", t) and re.search(r"(?<=\S)\s+(?=[-*]\s+)", line):
            expanded = re.sub(r"(?<=\S)\s+(?=[-*]\s+)", "\n", line)
            lines_out.extend(expanded.split("\n"))
        else:
            lines_out.append(line)
    return "\n".join(lines_out)


def _normalize_card(
    obj: Any,
    figure_id_to_rel: dict[str, str],
) -> dict[str, Any] | None:
    if not isinstance(obj, dict):
        return None
    front = obj.get("front")
    back = obj.get("back")
    if not isinstance(front, str) or not isinstance(back, str):
        return None
    front, back = front.strip(), back.strip()
    back = _normalize_inline_list_back(back)
    if not front or not back:
        return None
    tags = obj.get("tags")
    if tags is None:
        tags = []
    if not isinstance(tags, list):
        tags = []
    tags = [str(t) for t in tags if str(t).strip()]

    image_rel: str | None = None
    if figure_id_to_rel:
        raw = obj.get("image")
        if raw is None or raw is False:
            image_rel = None
        elif isinstance(raw, str):
            s = raw.strip()
            if s.lower() in ("null", "none", ""):
                image_rel = None
            elif s in figure_id_to_rel:
                image_rel = figure_id_to_rel[s]
            elif is_safe_deck_image_path(s) and s in set(figure_id_to_rel.values()):
                image_rel = s

    card: dict[str, Any] = {"front": front, "back": back, "tags": tags}
    if image_rel:
        card["image"] = image_rel
    return card


def dedupe_cards(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for c in cards:
        img = c.get("image")
        if not isinstance(img, str):
            img = ""
        k = (c["front"].lower(), c["back"].lower(), img.lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(c)
    return out


def _cisco_user_message(
    *,
    pdf_basename: str,
    chapter_label: str,
    truncated: bool,
    key_topic_excerpts: list[str],
    chapter_text: str,
) -> str:
    key_block = (
        "\n\n".join(f"--- KEY TOPIC excerpt {i + 1} ---\n{e}" for i, e in enumerate(key_topic_excerpts))
        if key_topic_excerpts
        else "(No KEY TOPIC callouts matched the pattern in this chapter.)"
    )
    return f"""You are helping with Cisco CCNP-style certification study.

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


def _jncia_user_message_text(
    *,
    pdf_basename: str,
    chapter_label: str,
    truncated: bool,
    chapter_text: str,
    figure_ids: list[str],
) -> str:
    fig_line = ", ".join(figure_ids) if figure_ids else "(no figures attached)"
    return f"""You are helping with Juniper Junos / JNCIA-style certification study (Day One / beginner-friendly material is OK).

Source PDF file name: {pdf_basename}
Chapter context label: {chapter_label}

Instructions:
- Produce clear, concise flashcards: CLI concepts, configuration snippets (as prose or short fenced blocks when helpful), protocol behavior, Junos-specific terminology, and troubleshooting cues.
- When a supplied figure belongs with the answer, set the card's "image" field to that figure id (e.g. "fig_001"). The viewer shows figures **only on the answer (back) side** (diagram above your prose, then the back text) — never on the question. Use at most one image per card; omit "image" when no figure fits.
- Prefer cards that leverage diagrams for topology, packet flow, or UI screenshots when figures support the explanation on the back.
- Avoid long verbatim quotes; paraphrase into exam-ready recall.
{"- NOTE: Chapter text was truncated for length; prefer cards from visible portions and attached figures." if truncated else ""}

Figure ids you may reference on cards: {fig_line}

=== Chapter text ===
{chapter_text}
"""


def _jncia_system_prompt(has_figures: bool) -> str:
    base = """You output only valid JSON (no markdown fences, no commentary): a JSON array of objects.
Each object must have:
- "front": string (question or prompt only — text; do not rely on an "image" on the front)
- "back": string (answer; the optional "image" is shown on the answer side above this text in the viewer)
- "tags": optional array of short strings (e.g. ["routing", "BGP"])
- Formatting: if the answer uses numbered (1. 2. …) or bullet (- / *) lists, put each list item on its own line in "back" (not a single run-on line).
"""
    if has_figures:
        base += """- "image": optional string — must be exactly one of the figure ids listed in the user message (e.g. "fig_001"), or omit the field entirely. If set, that figure appears on the **answer side only** (above the "back" text in the viewer).

Aim for thorough but readable coverage; typical output is 15–60 cards depending on chapter density."""
    else:
        base += """Do not include an "image" field.

Aim for thorough but readable coverage; typical output is 15–60 cards depending on chapter density."""
    return base


def generate_flashcards(
    *,
    api_key: str,
    model: str,
    chapter_text: str,
    key_topic_excerpts: list[str],
    chapter_label: str,
    pdf_basename: str,
    study_track: str = "cisco",
    figure_assets: list[FigureAsset] | None = None,
    deck_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Generate flashcards using the Anthropic API.

    ``study_track`` is ``"cisco"`` (KEY TOPIC + CCNP prompt) or ``"jncia"`` (Junos/JNCIA prompt, optional figures).
    For ``jncia`` with figures, pass ``deck_dir`` (deck output root) so image bytes can be read from disk.
    """
    truncated = False
    if len(chapter_text) > MAX_CHAPTER_CHARS:
        chapter_text = (
            chapter_text[: MAX_CHAPTER_CHARS // 2]
            + "\n\n[... middle truncated for model context ...]\n\n"
            + chapter_text[-MAX_CHAPTER_CHARS // 2 :]
        )
        truncated = True

    figure_id_to_rel: dict[str, str] = {}
    assets = list(figure_assets or [])
    if study_track == "jncia" and assets:
        figure_id_to_rel = {a.figure_id: a.rel_path for a in assets}

    if study_track == "jncia":
        figure_ids = [a.figure_id for a in assets]
        user_text = _jncia_user_message_text(
            pdf_basename=pdf_basename,
            chapter_label=chapter_label,
            truncated=truncated,
            chapter_text=chapter_text,
            figure_ids=figure_ids,
        )
        system = _jncia_system_prompt(has_figures=bool(assets))
        max_tokens = 12_288
    else:
        user_text = _cisco_user_message(
            pdf_basename=pdf_basename,
            chapter_label=chapter_label,
            truncated=truncated,
            key_topic_excerpts=key_topic_excerpts,
            chapter_text=chapter_text,
        )
        system = """You output only valid JSON (no markdown fences, no commentary): a JSON array of objects.
Each object must have:
- "front": string (question or prompt)
- "back": string (answer)
- "tags": optional array of short strings (e.g. ["routing", "OSPF"])
- Formatting: if the answer uses numbered (1. 2. …) or bullet (- / *) lists, put each list item on its own line in "back" (not a single run-on line).

Do not include an "image" field.

Aim for thorough but readable coverage; typical output is 15–60 cards depending on chapter density."""
        max_tokens = 8192

    user_content: str | list[dict[str, Any]]
    if study_track == "jncia" and assets and deck_dir is not None:
        blocks: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
        blocks.append({"type": "text", "text": "\n=== Attached figures (same chapter) ===\n"})
        for a in assets:
            path = deck_dir / a.rel_path
            raw = path.read_bytes()
            b64 = base64.standard_b64encode(raw).decode("ascii")
            blocks.append({"type": "text", "text": f"{a.figure_id} — PDF page {a.page}"})
            blocks.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": a.media_type, "data": b64},
                }
            )
        user_content = blocks
    else:
        user_content = user_text

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=0.25,
        system=system,
        messages=[{"role": "user", "content": user_content}],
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
    id_map = figure_id_to_rel if study_track == "jncia" else {}
    cards: list[dict[str, Any]] = []
    for item in data:
        norm = _normalize_card(item, id_map)
        if norm:
            cards.append(norm)
    return dedupe_cards(cards)
