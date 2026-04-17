from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _parse_created_at(raw: str | None) -> datetime:
    if not raw:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def _pdf_stem(meta: dict[str, Any], out_dir_name: str) -> str:
    pdf_path = meta.get("pdf_path")
    if isinstance(pdf_path, str) and pdf_path.strip():
        return Path(pdf_path).stem
    m = re.match(r"^(.+)_ch\d+_\d{8}_\d{6}$", out_dir_name)
    if m:
        return m.group(1)
    return out_dir_name


def _scope_key(meta: dict[str, Any]) -> tuple[Any, ...]:
    ch = meta.get("chapter")
    if isinstance(ch, int):
        return ("chapter", ch)
    pages = meta.get("pages")
    if isinstance(pages, list) and len(pages) == 2:
        try:
            return ("pages", int(pages[0]), int(pages[1]))
        except (TypeError, ValueError):
            pass
    title = meta.get("deck_title")
    if isinstance(title, str) and title:
        return ("title", title)
    return ("unknown",)


def _deck_rows(project_root: Path, output_dir: Path) -> list[dict[str, str]]:
    """Latest deck per (pdf stem, chapter/pages scope), relative URLs from project_root."""
    if not output_dir.is_dir():
        return []

    candidates: list[tuple[tuple[str, tuple[Any, ...]], datetime, Path, dict[str, Any]]] = []
    for deck_json in sorted(output_dir.rglob("deck.json")):
        try:
            data = json.loads(deck_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        meta = data.get("meta")
        if not isinstance(meta, dict):
            continue
        out_name = deck_json.parent.name
        stem = _pdf_stem(meta, out_name)
        scope = _scope_key(meta)
        created = _parse_created_at(meta.get("created_at") if isinstance(meta.get("created_at"), str) else None)
        candidates.append(((stem, scope), created, deck_json, meta))

    best: dict[tuple[str, tuple[Any, ...]], tuple[datetime, Path, dict[str, Any]]] = {}
    for key, created, deck_json, meta in candidates:
        prev = best.get(key)
        if prev is None or created > prev[0]:
            best[key] = (created, deck_json, meta)

    def _row_sort_key(kv: tuple[tuple[str, tuple[Any, ...]], tuple[datetime, Path, dict[str, Any]]]) -> tuple[str, tuple[Any, ...]]:
        (stem, scope), _ = kv
        return (stem.lower(), scope)

    rows: list[dict[str, str]] = []
    for (_stem, scope), (created, deck_json, meta) in sorted(best.items(), key=_row_sort_key):
        rel_deck = (deck_json.parent / "deck.html").resolve().relative_to(project_root.resolve())
        title = meta.get("deck_title") if isinstance(meta.get("deck_title"), str) else deck_json.parent.name
        ch = meta.get("chapter")
        if isinstance(ch, int):
            subtitle = f"Chapter {ch}"
        else:
            subtitle = "Deck"
        created_s = created.strftime("%Y-%m-%d %H:%M UTC") if created.year > 1 else ""
        rows.append(
            {
                "href": rel_deck.as_posix(),
                "title": title,
                "subtitle": subtitle,
                "when": created_s,
            }
        )
    return rows


def _deck_list_html(rows: list[dict[str, str]], empty_li: str) -> str:
    if not rows:
        return empty_li
    li_parts: list[str] = []
    for row in rows:
        title_e = html.escape(row["title"])
        sub_e = html.escape(row["subtitle"])
        when_e = html.escape(row["when"]) if row["when"] else ""
        when_html = f'<span class="when">{when_e}</span>' if when_e else ""
        li_parts.append(
            f'<li><a class="deck-link" href="{html.escape(row["href"], quote=True)}">'
            f'<span class="deck-title">{title_e}</span>'
            f'<span class="deck-sub">{sub_e}</span>{when_html}</a></li>'
        )
    return "\n    ".join(li_parts)


def write_library_index(project_root: Path) -> None:
    """Write project_root/index.html listing latest decks per track (Cisco + JNCIA output dirs)."""
    project_root = project_root.resolve()
    cisco_rows = _deck_rows(project_root, project_root / "pdf2flashcard_output")
    jncia_rows = _deck_rows(project_root, project_root / "pdf2flashcard_jncia_output")

    list_cisco = _deck_list_html(
        cisco_rows,
        '<li class="empty">No decks yet under <code>pdf2flashcard_output/</code>.</li>',
    )
    list_juniper = _deck_list_html(
        jncia_rows,
        '<li class="empty">No decks yet under <code>pdf2flashcard_jncia_output/</code>.</li>',
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>pdf2flashcard — library</title>
  <style>
    :root {{
      font-family: system-ui, sans-serif;
      background: #12141a;
      color: #e8eaef;
    }}
    body {{ margin: 0; min-height: 100vh; padding: 1.25rem; box-sizing: border-box; }}
    main {{ max-width: 720px; margin: 0 auto; }}
    h1 {{ font-size: 1.15rem; font-weight: 600; margin: 0 0 0.25rem 0; }}
    p.lead {{ margin: 0 0 1.25rem 0; opacity: 0.72; font-size: 0.9rem; line-height: 1.45; }}
    .grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0.75rem;
      margin-bottom: 1.5rem;
    }}
    @media (max-width: 560px) {{ .grid {{ grid-template-columns: 1fr; }} }}
    .track {{
      display: block;
      text-align: left;
      padding: 1rem 1rem;
      border-radius: 12px;
      border: 1px solid #3d4659;
      background: #1c2230;
      color: #e8eaef;
      text-decoration: none;
      cursor: pointer;
      font: inherit;
      width: 100%;
      box-sizing: border-box;
    }}
    .track:hover:not(:disabled) {{ background: #232a3d; border-color: #4a5570; }}
    .track:disabled {{
      opacity: 0.45;
      cursor: not-allowed;
    }}
    .track strong {{ display: block; font-size: 1rem; margin-bottom: 0.35rem; }}
    .track span {{ font-size: 0.8rem; opacity: 0.75; line-height: 1.35; }}
    .back {{
      background: transparent;
      border: none;
      color: #9aa3b5;
      font-size: 0.85rem;
      cursor: pointer;
      padding: 0 0 0.75rem 0;
      margin: 0;
    }}
    .back:hover {{ color: #c5cad6; }}
    #view-cisco h2,
    #view-juniper h2 {{ font-size: 1rem; margin: 0 0 0.75rem 0; font-weight: 600; }}
    ul.decks {{
      list-style: none;
      margin: 0;
      padding: 0;
    }}
    ul.decks li {{ margin: 0 0 0.5rem 0; }}
    ul.decks li.empty {{
      opacity: 0.75;
      font-size: 0.9rem;
      padding: 0.5rem 0;
    }}
    a.deck-link {{
      display: block;
      padding: 0.75rem 1rem;
      border-radius: 10px;
      border: 1px solid #3d4659;
      background: #1c2230;
      color: inherit;
      text-decoration: none;
    }}
    a.deck-link:hover {{ background: #232a3d; border-color: #4a5570; }}
    .deck-title {{ display: block; font-weight: 600; font-size: 0.95rem; margin-bottom: 0.2rem; }}
    .deck-sub {{ font-size: 0.8rem; opacity: 0.65; }}
    .when {{ display: block; font-size: 0.75rem; opacity: 0.5; margin-top: 0.35rem; }}
    [hidden] {{ display: none !important; }}
    footer {{ margin-top: 2rem; font-size: 0.75rem; opacity: 0.45; text-align: center; }}
  </style>
</head>
<body>
  <main>
    <div id="view-home">
      <h1>Study library</h1>
      <p class="lead">Choose a track, then open a chapter deck in your browser.</p>
      <div class="grid">
        <button type="button" class="track" id="open-cisco">
          <strong>Cisco CCNP</strong>
          <span>Flashcards from PDFs in <code>pdf2flashcard_output/</code> (latest run per chapter).</span>
        </button>
        <button type="button" class="track" id="open-juniper">
          <strong>Juniper JNCIA (Junos)</strong>
          <span>Decks from <code>junos-beginners-guide.pdf</code> under <code>pdf2flashcard_jncia_output/</code>.</span>
        </button>
      </div>
    </div>
    <div id="view-cisco" hidden>
      <button type="button" class="back" id="back-cisco">← Back</button>
      <h2>Cisco CCNP decks</h2>
      <ul class="decks">
    {list_cisco}
      </ul>
    </div>
    <div id="view-juniper" hidden>
      <button type="button" class="back" id="back-juniper">← Back</button>
      <h2>Juniper / Junos decks</h2>
      <ul class="decks">
    {list_juniper}
      </ul>
    </div>
    <footer>pdf2flashcard — run <code>pdf2flashcard serve</code> to open this page over HTTP.</footer>
  </main>
  <script>
(function () {{
  const home = document.getElementById("view-home");
  const cisco = document.getElementById("view-cisco");
  const juniper = document.getElementById("view-juniper");
  function applyHash() {{
    const h = location.hash;
    if (h === "#cisco") {{
      home.hidden = true;
      cisco.hidden = false;
      juniper.hidden = true;
    }} else if (h === "#juniper") {{
      home.hidden = true;
      cisco.hidden = true;
      juniper.hidden = false;
    }} else {{
      home.hidden = false;
      cisco.hidden = true;
      juniper.hidden = true;
    }}
  }}
  document.getElementById("open-cisco").addEventListener("click", function () {{
    location.hash = "#cisco";
  }});
  document.getElementById("open-juniper").addEventListener("click", function () {{
    location.hash = "#juniper";
  }});
  document.getElementById("back-cisco").addEventListener("click", function () {{
    location.hash = "";
  }});
  document.getElementById("back-juniper").addEventListener("click", function () {{
    location.hash = "";
  }});
  window.addEventListener("hashchange", applyHash);
  document.addEventListener("DOMContentLoaded", applyHash);
}})();
  </script>
</body>
</html>
"""
    (project_root / "index.html").write_text(page, encoding="utf-8")
