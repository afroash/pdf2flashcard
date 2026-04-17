from __future__ import annotations

import json
from html import escape
import os
from pathlib import Path
from typing import Any


def _library_hash_from_deck(deck: dict[str, Any]) -> str:
    meta = deck.get("meta")
    if isinstance(meta, dict) and meta.get("track") == "jncia":
        return "juniper"
    return "cisco"


def write_html_deck(path: Path, deck: dict[str, Any], *, library_index: Path | None = None) -> None:
    """Write a single-file HTML flip deck; deck must include meta + cards.

    If ``library_index`` is set, include a link back to that page (relative URL),
    with ``#cisco`` or ``#juniper`` from deck ``meta.track`` when present.
    """
    payload = json.dumps(deck, ensure_ascii=True)
    payload = payload.replace("</", "<\\/")
    page_title = (deck.get("meta") or {}).get("deck_title", "deck")
    lib_hash = _library_hash_from_deck(deck)

    back_nav = ""
    if library_index is not None:
        try:
            rel = os.path.relpath(library_index.resolve(), start=path.parent.resolve())
            href = f"{Path(rel).as_posix()}#{lib_hash}"
            back_nav = (
                f'<div class="top-nav"><a href="{escape(href, quote=True)}">'
                f"← Chapter list</a></div>"
            )
        except ValueError:
            pass

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Flashcards — {page_title}</title>
  <style>
    :root {{
      font-family: system-ui, sans-serif;
      background: #12141a;
      color: #e8eaef;
    }}
    body {{ margin: 0; min-height: 100vh; display: flex; flex-direction: column; align-items: center;
      padding: 1rem; box-sizing: border-box; }}
    h1 {{ font-size: 1rem; font-weight: 600; opacity: 0.85; margin: 0 0 0.75rem; text-align: center; }}
    .bar {{ width: min(720px, 100%); display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 0.5rem; gap: 0.5rem; flex-wrap: wrap; }}
    button {{
      background: #2a3142; color: #e8eaef; border: 1px solid #3d4659; border-radius: 8px;
      padding: 0.45rem 0.9rem; cursor: pointer; font-size: 0.9rem;
    }}
    button:hover {{ background: #343d52; }}
    .card-wrap {{
      width: min(720px, 100%); flex: 1 1 auto; display: flex; align-items: center; justify-content: center;
      perspective: 1200px; min-height: min(300px, 36vh);
    }}
    .card-wrap.has-figure {{
      min-height: clamp(380px, 82vh, 900px);
      align-items: stretch;
    }}
    .card {{
      width: 100%; min-height: min(240px, 32vh); position: relative; cursor: pointer;
      transform-style: preserve-3d; transition: transform 0.35s ease;
      align-self: center;
    }}
    .card-wrap.has-figure .card {{
      min-height: clamp(340px, 74vh, 820px);
      align-self: stretch;
      max-width: 720px;
    }}
    .card.flipped {{ transform: rotateY(180deg); }}
    .face {{
      position: absolute; inset: 0; backface-visibility: hidden; border-radius: 12px;
      padding: 1.25rem; box-sizing: border-box; display: flex; align-items: center; justify-content: center;
      text-align: center; line-height: 1.45; border: 1px solid #3d4659;
    }}
    .front {{ background: #1c2230; }}
    .back {{
      background: #232a3d; transform: rotateY(180deg);
      align-items: stretch;
      justify-content: flex-start;
    }}
    .back-content {{
      width: 100%;
      height: 100%;
      max-height: min(52vh, 520px);
      overflow-y: auto;
      text-align: left;
      line-height: 1.5;
      padding-right: 0.25rem;
      box-sizing: border-box;
    }}
    .back-content.has-figure {{
      max-height: min(72vh, 800px);
      display: flex;
      flex-direction: column;
      gap: 0.75rem;
    }}
    .back-figure {{
      flex-shrink: 0;
    }}
    .back-figure img {{
      display: block;
      max-width: 100%;
      height: auto;
      max-height: min(38vh, 420px);
      object-fit: contain;
      border-radius: 8px;
      border: 1px solid #3d4659;
    }}
    .back-content.has-figure .back-text {{
      flex: 1 1 auto;
      min-height: 0;
      overflow-y: auto;
    }}
    .back-content p {{
      margin: 0 0 0.7rem 0;
    }}
    .back-content p:last-child {{
      margin-bottom: 0;
    }}
    .back-content ol,
    .back-content ul {{
      margin: 0 0 0.75rem 1.2rem;
      padding-left: 1rem;
    }}
    .back-content li {{
      margin: 0.2rem 0;
    }}
    .back-content pre {{
      margin: 0 0 0.8rem 0;
      padding: 0.6rem 0.75rem;
      border-radius: 8px;
      border: 1px solid #46516b;
      background: #181f2f;
      overflow-x: auto;
      white-space: pre;
    }}
    .back-content code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.9em;
      background: #1b2436;
      border-radius: 4px;
      padding: 0.1rem 0.3rem;
    }}
    .back-content pre code {{
      background: transparent;
      border-radius: 0;
      padding: 0;
    }}
    .hint {{ font-size: 0.75rem; opacity: 0.55; margin-top: 1rem; text-align: center; }}
    .progress {{ font-size: 0.85rem; opacity: 0.7; }}
    .top-nav {{
      width: min(720px, 100%);
      margin-bottom: 0.35rem;
    }}
    .top-nav a {{
      color: #9aa3b5;
      font-size: 0.85rem;
      text-decoration: none;
    }}
    .top-nav a:hover {{ color: #c5cad6; }}
  </style>
</head>
<body>
  {back_nav}
  <h1 id="title"></h1>
  <div class="bar">
    <span class="progress" id="progress"></span>
    <div>
      <button type="button" id="prev">Prev</button>
      <button type="button" id="flip">Flip (Space)</button>
      <button type="button" id="next">Next</button>
    </div>
  </div>
  <div class="card-wrap" id="cardWrap">
    <div class="card" id="card" tabindex="0">
      <div class="face front" id="faceFront"></div>
      <div class="face back" id="faceBack"></div>
    </div>
  </div>
  <p class="hint">Click the card or press Space to flip. ← → for prev/next.</p>
  <script type="application/json" id="deck-data">{payload}</script>
  <script>
(function () {{
  const el = document.getElementById("deck-data");
  const deck = JSON.parse(el.textContent);
  const cards = deck.cards || [];
  const meta = deck.meta || {{}};
  document.getElementById("title").textContent = meta.deck_title || "Flashcards";
  let i = 0;
  let flipped = false;
  const cardWrap = document.getElementById("cardWrap");
  const card = document.getElementById("card");
  const faceFront = document.getElementById("faceFront");
  const faceBack = document.getElementById("faceBack");
  const progress = document.getElementById("progress");

  function escapeHtml(value) {{
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function renderInline(value) {{
    return escapeHtml(value).replace(/`([^`]+)`/g, "<code>$1</code>");
  }}

  function isCommandLine(line) {{
    const trimmed = line.trim();
    if (!trimmed) return false;
    if (/^[#$>]/.test(trimmed)) return true;
    const keywords = [
      "show ", "configure", "conf t", "ip ", "ipv6 ", "interface ", "router ",
      "switchport ", "no ", "vrf ", "vlan ", "spanning-tree ", "line vty ",
      "hostname ", "enable", "copy ", "write ", "ping ", "traceroute "
    ];
    const lower = trimmed.toLowerCase();
    return keywords.some((k) => lower.startsWith(k));
  }}

  function normalizeInlineListMarkersInText(text) {{
    const raw = String(text || "").replace(/\\r\\n/g, "\\n");
    const lines = raw.split("\\n");
    const out = [];
    let inFence = false;
    for (const line of lines) {{
      if (/^\\s*```/.test(line)) {{
        inFence = !inFence;
        out.push(line);
        continue;
      }}
      if (inFence) {{
        out.push(line);
        continue;
      }}
      const t = line.trim();
      if (/^\\d+\\.\\s+/.test(t)) {{
        const parts = line.replace(/\\s+(?=\\d+\\.\\s+)/g, "\\n").split("\\n");
        for (let j = 0; j < parts.length; j++) out.push(parts[j]);
      }} else if (/^[-*]\\s+/.test(t)) {{
        const parts = line.replace(/\\s+(?=[-*]\\s+)/g, "\\n").split("\\n");
        for (let j = 0; j < parts.length; j++) out.push(parts[j]);
      }} else {{
        out.push(line);
      }}
    }}
    return out.join("\\n");
  }}

  function renderTextAsHtml(text) {{
    const source = normalizeInlineListMarkersInText(String(text || "")).trim();
    if (!source) return "<p></p>";

    const lines = source.split("\\n");
    const blocks = [];
    let i = 0;

    function skipBlank() {{
      while (i < lines.length && !lines[i].trim()) i += 1;
    }}

    while (i < lines.length) {{
      skipBlank();
      if (i >= lines.length) break;

      if (/^\s*```/.test(lines[i])) {{
        i += 1;
        const code = [];
        while (i < lines.length && !/^\s*```/.test(lines[i])) {{
          code.push(lines[i]);
          i += 1;
        }}
        if (i < lines.length) i += 1;
        blocks.push("<pre><code>" + escapeHtml(code.join("\\n")) + "</code></pre>");
        continue;
      }}

      if (/^\s*\d+\.\s+/.test(lines[i])) {{
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {{
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
          i += 1;
        }}
        blocks.push("<ol>" + items.map((x) => "<li>" + renderInline(x.trim()) + "</li>").join("") + "</ol>");
        continue;
      }}

      if (/^\s*[-*]\s+/.test(lines[i])) {{
        const items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {{
          items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
          i += 1;
        }}
        blocks.push("<ul>" + items.map((x) => "<li>" + renderInline(x.trim()) + "</li>").join("") + "</ul>");
        continue;
      }}

      const paragraphLines = [];
      while (i < lines.length && lines[i].trim() && !/^\s*```/.test(lines[i]) && !/^\s*\d+\.\s+/.test(lines[i]) && !/^\s*[-*]\s+/.test(lines[i])) {{
        paragraphLines.push(lines[i]);
        i += 1;
      }}
      const meaningful = paragraphLines.map((x) => x.trim()).filter(Boolean);
      if (!meaningful.length) {{
        continue;
      }}
      if (meaningful.length >= 2 && meaningful.every(isCommandLine)) {{
        blocks.push("<pre><code>" + escapeHtml(meaningful.join("\\n")) + "</code></pre>");
      }} else {{
        blocks.push("<p>" + renderInline(meaningful.join(" ")) + "</p>");
      }}
    }}

    return blocks.join("");
  }}

  function renderBackContent(text, image) {{
    const body = renderTextAsHtml(text);
    if (image && isSafeDeckImage(image)) {{
      const fig =
        '<div class="back-figure"><img src="' +
        escapeHtml(image) +
        '" alt="" loading="lazy"></div>';
      return (
        "<div class='back-content has-figure'>" +
        fig +
        "<div class='back-text'>" +
        body +
        "</div></div>"
      );
    }}
    return "<div class='back-content'>" + body + "</div>";
  }}

  function isSafeDeckImage(src) {{
    return typeof src === "string" && /^figures\\/fig_\\d{{3}}_p\\d+\\.png$/.test(src);
  }}

  function render() {{
    if (!cards.length) {{
      faceFront.textContent = "No cards.";
      faceBack.textContent = "";
      progress.textContent = "";
      cardWrap.classList.remove("has-figure");
      return;
    }}
    const c = cards[i];
    const hasFig = !!(c.image && isSafeDeckImage(c.image));
    if (hasFig) {{
      cardWrap.classList.add("has-figure");
    }} else {{
      cardWrap.classList.remove("has-figure");
    }}
    faceFront.textContent = c.front;
    faceBack.innerHTML = renderBackContent(c.back, c.image);
    progress.textContent = (i + 1) + " / " + cards.length;
    flipped = false;
    card.classList.remove("flipped");
  }}

  function flip() {{
    if (!cards.length) return;
    flipped = !flipped;
    card.classList.toggle("flipped", flipped);
    if (flipped) {{
      const bc = faceBack.querySelector(".back-content");
      if (bc) bc.scrollTop = 0;
    }}
  }}

  function prev() {{
    if (i > 0) {{ i--; render(); }}
  }}
  function next() {{
    if (i < cards.length - 1) {{ i++; render(); }}
  }}

  document.getElementById("flip").addEventListener("click", flip);
  document.getElementById("prev").addEventListener("click", prev);
  document.getElementById("next").addEventListener("click", next);
  card.addEventListener("click", flip);
  document.addEventListener("keydown", function (e) {{
    if (e.code === "Space") {{ e.preventDefault(); flip(); }}
    else if (e.code === "ArrowLeft") prev();
    else if (e.code === "ArrowRight") next();
  }});
  render();
  card.focus();
}})();
  </script>
</body>
</html>
"""
    path.write_text(html, encoding="utf-8")
