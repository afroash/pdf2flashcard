from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def load_deck(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "cards" not in data:
        raise ValueError(f"Invalid deck file (expected object with 'cards'): {path}")
    return data


def run_review(deck_path: Path) -> None:
    deck = load_deck(deck_path)
    cards: list[dict[str, Any]] = deck.get("cards") or []
    if not cards:
        print("No cards in deck.", file=sys.stderr)
        return
    meta = deck.get("meta") or {}
    title = meta.get("deck_title", deck_path.name)
    print(f"Review: {title} ({len(cards)} cards). Commands: [Enter] reveal, [n] next, [q] quit\n")

    for idx, c in enumerate(cards, start=1):
        print(f"\n--- Card {idx}/{len(cards)} ---\n")
        print(c.get("front", "").strip())
        img = c.get("image")
        if isinstance(img, str) and img.strip():
            print(f"(figure: {img.strip()})")
        line = input("\n[Enter] show back, or 'q' to quit: ").strip().lower()
        if line == "q":
            print("Stopped.")
            return
        print("\n" + (c.get("back", "") or "").strip())
        nxt = input("\n[Enter] next card, 'q' quit: ").strip().lower()
        if nxt == "q":
            print("Stopped.")
            return
    print("\nDone.")
