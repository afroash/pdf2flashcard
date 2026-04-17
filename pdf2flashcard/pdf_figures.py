from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import fitz


@dataclass(frozen=True)
class FigureAsset:
    """One embedded figure extracted from a PDF page range."""

    figure_id: str
    page: int
    rel_path: str
    media_type: str


_SAFE_NAME = re.compile(r"^figures/fig_\d{3}_p\d+\.png$")


def is_safe_deck_image_path(s: str) -> bool:
    return bool(_SAFE_NAME.match(s))


def _pixmap_shrink_to_max(pix: fitz.Pixmap, max_pixel_side: int) -> fitz.Pixmap:
    while max(pix.width, pix.height) > max_pixel_side:
        pix.shrink(1)
    return pix


def _xref_to_png_bytes(doc: fitz.Document, xref: int, max_pixel_side: int) -> bytes | None:
    try:
        raw = doc.extract_image(xref)
    except Exception:
        return None
    img_bytes = raw.get("image")
    if not isinstance(img_bytes, (bytes, bytearray)):
        return None
    img_bytes = bytes(img_bytes)
    ext = str(raw.get("ext") or "").lower()

    pix: fitz.Pixmap | None = None
    try:
        if ext in ("png", "jpeg", "jpg", "bmp", "gif", "tiff", "webp"):
            pix = fitz.Pixmap(img_bytes)
        else:
            pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 5:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        elif pix.alpha:
            pix = fitz.Pixmap(pix, 0)
        pix = _pixmap_shrink_to_max(pix, max_pixel_side)
        return pix.tobytes("png")
    except Exception:
        return None
    finally:
        if pix is not None:
            pix = None


def extract_chapter_figures(
    pdf_path: Path,
    start_page_1based: int,
    end_page_1based: int,
    figures_dir: Path,
    *,
    min_side: int = 100,
    max_figures: int = 20,
    max_pixel_side: int = 1568,
) -> list[FigureAsset]:
    """Pull embedded images from the inclusive page range into ``figures_dir``.

    Skips tiny bitmaps (icons), dedupes by xref, prefers larger images, caps count.
    Files are written as PNG: ``figures/fig_NNN_pP.png`` (paths relative to deck root).
    """
    figures_dir.mkdir(parents=True, exist_ok=True)
    deck_root = figures_dir.parent

    doc = fitz.open(pdf_path)
    try:
        start = max(1, start_page_1based)
        end = min(len(doc), end_page_1based)
        seen_xref: set[int] = set()
        candidates: list[tuple[int, int, int, int]] = []  # -area, xref, page_1, order

        order = 0
        for p1 in range(start, end + 1):
            page = doc[p1 - 1]
            for info in page.get_images(full=True):
                xref = int(info[0])
                if xref in seen_xref:
                    continue
                seen_xref.add(xref)
                try:
                    raw = doc.extract_image(xref)
                except Exception:
                    continue
                w = int(raw.get("width") or 0)
                h = int(raw.get("height") or 0)
                if w < min_side or h < min_side:
                    continue
                area = w * h
                order += 1
                candidates.append((-area, xref, p1, order))

        candidates.sort(key=lambda t: (t[0], t[3]))
        chosen = candidates[:max_figures]

        assets: list[FigureAsset] = []
        for idx, (_neg_area, xref, page_1, _ord) in enumerate(chosen, start=1):
            fig_id = f"fig_{idx:03d}"
            rel = f"figures/{fig_id}_p{page_1}.png"
            png = _xref_to_png_bytes(doc, xref, max_pixel_side)
            if not png:
                continue
            out_path = deck_root / rel
            out_path.write_bytes(png)
            assets.append(FigureAsset(figure_id=fig_id, page=page_1, rel_path=rel, media_type="image/png"))
        return assets
    finally:
        doc.close()
