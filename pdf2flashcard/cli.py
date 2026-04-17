from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from pdf2flashcard import __version__
from pdf2flashcard.export_anki import write_apkg, write_tsv
from pdf2flashcard.export_html import write_html_deck
from pdf2flashcard.index_html import write_library_index
from pdf2flashcard.key_topics import DEFAULT_KEY_TOPIC_PATTERN, extract_key_topic_excerpts
from pdf2flashcard.llm_cards import DEFAULT_MODEL, generate_flashcards
from pdf2flashcard.pdf_chapter import extract_chapter
from pdf2flashcard.pdf_figures import extract_chapter_figures
from pdf2flashcard.review import run_review


def _refresh_library_index(project_root: Path) -> None:
    try:
        write_library_index(project_root)
    except Exception as e:
        print(f"Warning: could not refresh index.html: {e}", file=sys.stderr)


def _parse_pages(s: str) -> tuple[int, int]:
    parts = s.replace("–", "-").split("-", 1)
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("Pages must be START-END (1-based, inclusive).")
    a, b = int(parts[0].strip()), int(parts[1].strip())
    if a < 1 or b < a:
        raise argparse.ArgumentTypeError("Invalid page range.")
    return a, b


def _default_out_dir(pdf: Path, chapter: int | None, track: str) -> Path:
    stem = pdf.stem.replace(" ", "_")[:80]
    ch = f"ch{chapter}" if chapter is not None else "pages"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    root = "pdf2flashcard_jncia_output" if track == "jncia" else "pdf2flashcard_output"
    return Path.cwd() / root / f"{stem}_{ch}_{ts}"


def cmd_generate(args: argparse.Namespace) -> int:
    load_dotenv()
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Missing ANTHROPIC_API_KEY (set env or use a .env file).", file=sys.stderr)
        return 1

    pdf = Path(args.pdf).expanduser().resolve()
    if not pdf.is_file():
        print(f"PDF not found: {pdf}", file=sys.stderr)
        return 1

    pages = _parse_pages(args.pages) if args.pages else None
    chapter = args.chapter
    if chapter is None and pages is None:
        print("Provide --chapter N and/or --pages START-END.", file=sys.stderr)
        return 1

    try:
        span = extract_chapter(pdf, chapter, pages)
    except (ValueError, RuntimeError) as e:
        print(str(e), file=sys.stderr)
        return 1

    track = str(args.track)
    if track == "jncia":
        key_excerpts: list[str] = []
        pattern = ""
    else:
        pattern = args.key_topic_pattern or DEFAULT_KEY_TOPIC_PATTERN
        key_excerpts = extract_key_topic_excerpts(span.text, pattern)

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else _default_out_dir(pdf, chapter, track)
    out_dir.mkdir(parents=True, exist_ok=True)

    figure_assets = None
    if track == "jncia":
        fig_dir = out_dir / "figures"
        figure_assets = extract_chapter_figures(
            pdf,
            span.start_page_1based,
            span.end_page_1based,
            fig_dir,
        )
        print(f"Extracted {len(figure_assets)} figure(s) into {fig_dir.name}/", file=sys.stderr)

    model = args.model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
    ch_label = f"Chapter {chapter}" if chapter is not None else f"Pages {span.start_page_1based}-{span.end_page_1based}"

    if track == "jncia":
        print(
            f"Extracted {span.source}: {ch_label}, pages {span.start_page_1based}-{span.end_page_1based}, "
            f"{len(span.text)} chars (JNCIA track: no KEY TOPIC extraction).",
            file=sys.stderr,
        )
    else:
        print(
            f"Extracted {span.source}: {ch_label}, pages {span.start_page_1based}-{span.end_page_1based}, "
            f"{len(span.text)} chars, {len(key_excerpts)} KEY TOPIC excerpt(s).",
            file=sys.stderr,
        )
    print(f"Calling Anthropic model {model!r}…", file=sys.stderr)
    try:
        cards = generate_flashcards(
            api_key=api_key,
            model=model,
            chapter_text=span.text,
            key_topic_excerpts=key_excerpts,
            chapter_label=ch_label,
            pdf_basename=pdf.name,
            study_track=track,
            figure_assets=figure_assets,
            deck_dir=out_dir,
        )
    except Exception as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1

    deck_title = f"{pdf.stem} — {ch_label}"
    meta: dict = {
        "deck_title": deck_title,
        "track": track,
        "pdf_path": str(pdf),
        "chapter": chapter,
        "pages": [span.start_page_1based, span.end_page_1based],
        "chapter_detection": span.source,
        "model": model,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "key_topic_excerpt_count": len(key_excerpts),
        "card_count": len(cards),
    }
    if track != "jncia":
        meta["key_topic_pattern"] = pattern
    if track == "jncia" and figure_assets is not None:
        meta["figure_count"] = len(figure_assets)

    deck = {
        "version": 1,
        "meta": meta,
        "cards": cards,
    }

    json_path = out_dir / "deck.json"
    json_path.write_text(json.dumps(deck, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {json_path} ({len(cards)} cards)")

    if not args.no_html:
        html_path = out_dir / "deck.html"
        write_html_deck(html_path, deck, library_index=Path.cwd() / "index.html")
        print(f"Wrote {html_path}")

    if not args.no_tsv:
        tsv_path = out_dir / "deck.tsv"
        write_tsv(tsv_path, cards)
        print(f"Wrote {tsv_path}")

    if args.apkg:
        apkg_path = out_dir / "deck.apkg"
        try:
            write_apkg(apkg_path, cards, deck_title[:100])
            print(f"Wrote {apkg_path}")
        except Exception as e:
            print(f"Failed to write .apkg: {e}", file=sys.stderr)
            return 1

    _refresh_library_index(Path.cwd())
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    deck_path = Path(args.deck).expanduser().resolve()
    if not deck_path.is_file():
        print(f"Deck not found: {deck_path}", file=sys.stderr)
        return 1
    try:
        run_review(deck_path)
    except (ValueError, json.JSONDecodeError) as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


def cmd_rebuild_html(args: argparse.Namespace) -> int:
    deck_paths: list[Path] = []
    if args.deck:
        deck = Path(args.deck).expanduser().resolve()
        if not deck.is_file():
            print(f"Deck not found: {deck}", file=sys.stderr)
            return 1
        deck_paths = [deck]
    else:
        root = Path(args.root).expanduser().resolve()
        if not root.is_dir():
            print(f"Root directory not found: {root}", file=sys.stderr)
            return 1
        deck_paths = sorted(root.rglob("deck.json"))
        if not deck_paths:
            print(f"No deck.json files found under {root}", file=sys.stderr)
            return 1

    success = 0
    failed = 0
    for deck_path in deck_paths:
        try:
            deck_data = json.loads(deck_path.read_text(encoding="utf-8"))
            if not isinstance(deck_data, dict):
                raise ValueError("Top-level JSON must be an object.")
            html_path = deck_path.with_name("deck.html")
            write_html_deck(html_path, deck_data, library_index=Path.cwd() / "index.html")
            print(f"Wrote {html_path}")
            success += 1
        except Exception as e:
            print(f"Failed {deck_path}: {e}", file=sys.stderr)
            failed += 1
    print(f"rebuild-html summary: processed={len(deck_paths)} success={success} failed={failed}", file=sys.stderr)
    return 1 if failed else 0


def cmd_build_index(args: argparse.Namespace) -> int:
    root = Path(args.project).expanduser().resolve()
    if not root.is_dir():
        print(f"Project directory not found: {root}", file=sys.stderr)
        return 1
    try:
        write_library_index(root)
    except Exception as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"Wrote {root / 'index.html'}", file=sys.stderr)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    root = Path(args.directory).expanduser().resolve()
    if not root.is_dir():
        print(f"Directory not found: {root}", file=sys.stderr)
        return 1
    host = str(args.host)
    port = int(args.port)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))

    try:
        with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
            url = f"http://{host}:{port}/index.html"
            print(f"Serving {root} — open {url}", file=sys.stderr)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                print("\nStopped.", file=sys.stderr)
    except OSError as e:
        print(f"Could not bind {host}:{port}: {e}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pdf2flashcard",
        description="PDF chapters + KEY TOPIC callouts → Anthropic flashcards → JSON/HTML/TSV/Anki.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="Extract chapter, call LLM, write deck bundle.")
    g.add_argument("--pdf", required=True, help="Path to PDF.")
    g.add_argument("--chapter", type=int, default=None, help="Chapter number (1-based).")
    g.add_argument(
        "--pages",
        default=None,
        help="Override chapter detection: START-END inclusive (1-based PDF pages).",
    )
    g.add_argument(
        "--track",
        choices=("cisco", "jncia"),
        default="cisco",
        help='Study track: "cisco" (KEY TOPIC + CCNP prompt, ./pdf2flashcard_output/) or '
        '"jncia" (Junos/JNCIA + figures, ./pdf2flashcard_jncia_output/).',
    )
    g.add_argument(
        "--key-topic-pattern",
        default=None,
        help=f"Regex for KEY TOPIC markers (default: {DEFAULT_KEY_TOPIC_PATTERN!r}; ignored for --track jncia).",
    )
    g.add_argument("--out-dir", default=None, help="Output directory (default: ./pdf2flashcard_output/...).")
    g.add_argument("--model", default=None, help=f"Anthropic model id (default: env ANTHROPIC_MODEL or {DEFAULT_MODEL}).")
    g.add_argument("--no-html", action="store_true", help="Skip deck.html.")
    g.add_argument("--no-tsv", action="store_true", help="Skip deck.tsv.")
    g.add_argument("--apkg", action="store_true", help="Also write deck.apkg (Anki package).")
    g.set_defaults(func=cmd_generate)

    r = sub.add_parser("review", help="Terminal review loop from deck.json.")
    r.add_argument("--deck", required=True, help="Path to deck.json.")
    r.set_defaults(func=cmd_review)

    rh = sub.add_parser("rebuild-html", help="Rebuild deck.html from existing deck.json files.")
    rg = rh.add_mutually_exclusive_group(required=True)
    rg.add_argument("--deck", default=None, help="Single deck.json to rebuild.")
    rg.add_argument(
        "--root",
        default=None,
        help="Directory to scan recursively for deck.json files (e.g. ./pdf2flashcard_output).",
    )
    rh.set_defaults(func=cmd_rebuild_html)

    bi = sub.add_parser(
        "build-index",
        help="Write index.html at project root from pdf2flashcard_output/ and pdf2flashcard_jncia_output/.",
    )
    bi.add_argument(
        "--project",
        default=".",
        help="Project root containing pdf2flashcard_output/ and index.html (default: current directory).",
    )
    bi.set_defaults(func=cmd_build_index)

    sv = sub.add_parser("serve", help="HTTP server for the project (index + deck HTML).")
    sv.add_argument(
        "--directory",
        default=".",
        help="Directory to serve (default: current directory).",
    )
    sv.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1).")
    sv.add_argument("--port", type=int, default=8000, help="Port (default: 8000).")
    sv.set_defaults(func=cmd_serve)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    code = args.func(args)
    raise SystemExit(code)
