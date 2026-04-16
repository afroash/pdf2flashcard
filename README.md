# pdf2flashcard

Extract a chapter from a certification-style PDF (bookmarks or “Chapter N” headings), find **KEY TOPIC** callouts, ask Anthropic for flashcards, and write a small study bundle:

- `deck.json` — canonical deck + metadata
- `deck.html` — flip cards in the browser (no server)
- `deck.tsv` — import into Anki (map Front / Back / Tags)
- `deck.apkg` — optional Anki package (`--apkg`)

## Setup

```bash
uv sync
cp .env.example .env
# edit .env and set ANTHROPIC_API_KEY
```

A copy of the ENCOR cert guide can live in the project root as `CCNP-ENT-ENCOR.pdf` (see `.gitignore` if you prefer not to commit it).

## Usage

```bash
uv run pdf2flashcard generate --pdf ./CCNP-ENT-ENCOR.pdf --chapter 7

# Default model is Claude Sonnet 4.5 (`claude-sonnet-4-5-20250929`). Override if needed:
# uv run pdf2flashcard generate ... --model claude-sonnet-4-20250514

# If chapter detection fails, pin pages (1-based, inclusive):
uv run pdf2flashcard generate --pdf ./book.pdf --chapter 7 --pages 120-180

# Custom KEY TOPIC marker regex:
uv run pdf2flashcard generate --pdf ./book.pdf --chapter 3 --key-topic-pattern '(?i)key\s+topic'

# Output directory (default: ./pdf2flashcard_output/<name>_chN_<timestamp>/)
uv run pdf2flashcard generate --pdf ./book.pdf --chapter 2 --out-dir ./runs/ch2

# Anki package + skip HTML:
uv run pdf2flashcard generate --pdf ./book.pdf --chapter 1 --apkg --no-html
```

Terminal review:

```bash
uv run pdf2flashcard review --deck ./pdf2flashcard_output/.../deck.json
```

Rebuild HTML from existing deck JSON (no new LLM calls):

```bash
# One deck
uv run pdf2flashcard rebuild-html --deck ./pdf2flashcard_output/.../deck.json

# Entire output tree (chapters 1-6, etc.)
uv run pdf2flashcard rebuild-html --root ./pdf2flashcard_output
```

## Browser library (`index.html`)

After each successful `generate`, the CLI refreshes **`index.html`** at the **current working directory** (same place as the default `./pdf2flashcard_output/` tree). It lists **Cisco** decks (everything under `pdf2flashcard_output/`), keeping only the **latest** `deck.json` per PDF + chapter (or per page span when chapter is absent).

- Open `index.html` directly, or serve the project: `uv run pdf2flashcard serve` then visit http://127.0.0.1:8000/index.html (use `--host`, `--port`, `--directory` as needed).
- Regenerate the index without running the LLM: `uv run pdf2flashcard build-index` (optional `--project` directory, default `.`).

## Back-side formatting in HTML

Card backs now render with Markdown + auto-formatting:

- Numbered lines like `1.`, `2.` render as ordered lists.
- Bullet lines like `- item` or `* item` render as unordered lists.
- Fenced code blocks (triple backticks) render in code blocks.
- Inline code in backticks renders as monospace inline code.
- Command-like multi-line blocks (for example `show`, `ip`, `interface`, `switchport`, `router`) are auto-rendered as code blocks.
- Regular prose remains paragraph text.

## Limits

- Text must be extractable from the PDF (not image-only scans without OCR).
- Very long chapters are truncated for the model; prefer `--pages` to split, or run multiple passes.

## Entry point

Use `uv run pdf2flashcard` (see `[project.scripts]` in `pyproject.toml`). The root `main.py` is only a placeholder from `uv init`.
