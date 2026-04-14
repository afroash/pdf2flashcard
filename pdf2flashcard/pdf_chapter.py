from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import fitz


@dataclass
class ChapterSpan:
    """Extracted chapter text with provenance."""

    chapter: Optional[int]
    start_page_1based: int
    end_page_1based: int
    source: str  # "pages" | "toc" | "heading"
    text: str


CHAPTER_IN_TITLE = re.compile(r"(?i)(?:chapter|ch\.)\s*(\d+)\b")


def _extract_pages_text(doc: fitz.Document, start_1: int, end_1: int) -> str:
    start_1 = max(1, start_1)
    end_1 = min(len(doc), end_1)
    if start_1 > end_1:
        return ""
    chunks: list[str] = []
    for p in range(start_1 - 1, end_1):
        chunks.append(doc[p].get_text())
    return "\n\n".join(chunks)


def _find_chapter_pages_from_toc(doc: fitz.Document, chapter: int) -> Optional[tuple[int, int]]:
    toc = doc.get_toc()
    if not toc:
        return None
    hits: list[tuple[int, int]] = []  # (chapter_num, page_1based)
    for _lvl, title, page in toc:
        m = CHAPTER_IN_TITLE.search(title)
        if not m:
            continue
        try:
            n = int(m.group(1))
        except ValueError:
            continue
        hits.append((n, page))
    hits.sort(key=lambda x: (x[1], x[0]))
    for i, (n, start_p) in enumerate(hits):
        if n != chapter:
            continue
        if i + 1 < len(hits):
            next_p = hits[i + 1][1]
            end_p = max(start_p, next_p - 1)
        else:
            end_p = len(doc)
        return (start_p, min(end_p, len(doc)))
    return None


def _page_for_offset(big: str, pos: int) -> int:
    """1-based PDF page containing this character offset in the augmented string."""
    markers = list(re.finditer(r"<<<PDF_PAGE_(\d+)>>>\n", big))
    if not markers:
        return 1
    for i, m in enumerate(markers):
        if m.start() <= pos < m.end():
            return int(m.group(1))
        if m.end() <= pos:
            if i + 1 >= len(markers) or pos < markers[i + 1].start():
                return int(m.group(1))
    return int(markers[-1].group(1))


def _find_chapter_pages_from_headings(doc: fitz.Document, chapter: int) -> Optional[tuple[int, int]]:
    parts: list[str] = []
    for i in range(len(doc)):
        parts.append(f"<<<PDF_PAGE_{i + 1}>>>\n")
        parts.append(doc[i].get_text())
    big = "".join(parts)
    any_ch = re.compile(r"(?ims)(?:^|\n)\s*(?:chapter|ch\.)\s*(\d+)\b")
    m0 = None
    for m in any_ch.finditer(big):
        if int(m.group(1)) == chapter:
            m0 = m
            break
    if not m0:
        return None
    start_page = _page_for_offset(big, m0.start())
    end_page = len(doc)
    for m in any_ch.finditer(big, m0.end()):
        n = int(m.group(1))
        if n != chapter:
            next_chapter_first_page = _page_for_offset(big, m.start())
            end_page = max(start_page, next_chapter_first_page - 1)
            break
    return (start_page, min(end_page, len(doc)))


def extract_chapter(
    pdf_path: Path,
    chapter: Optional[int],
    pages: Optional[tuple[int, int]],
) -> ChapterSpan:
    doc = fitz.open(pdf_path)
    try:
        if pages is not None:
            start, end = pages
            if start < 1 or end < start or end > len(doc):
                raise ValueError(
                    f"Invalid --pages {start}-{end}: document has {len(doc)} pages (1-based)."
                )
            text = _extract_pages_text(doc, start, end)
            return ChapterSpan(
                chapter=chapter,
                start_page_1based=start,
                end_page_1based=end,
                source="pages",
                text=text,
            )
        if chapter is None:
            raise ValueError("Provide --chapter or --pages START-END.")

        span = _find_chapter_pages_from_toc(doc, chapter)
        source = "toc"
        if span is None:
            span = _find_chapter_pages_from_headings(doc, chapter)
            source = "heading"
        if span is None:
            raise ValueError(
                f"Could not locate chapter {chapter} in {pdf_path.name}. "
                "Try --pages START-END (1-based, inclusive)."
            )
        start_p, end_p = span
        text = _extract_pages_text(doc, start_p, end_p)
        return ChapterSpan(
            chapter=chapter,
            start_page_1based=start_p,
            end_page_1based=end_p,
            source=source,
            text=text,
        )
    finally:
        doc.close()
