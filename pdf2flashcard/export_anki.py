from __future__ import annotations

import csv
import random
from pathlib import Path
from typing import Any

import genanki


def write_tsv(path: Path, cards: list[dict[str, Any]]) -> None:
    """Tab-separated for Anki import: Front, Back, Tags."""
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        w.writerow(["Front", "Back", "Tags"])
        for c in cards:
            tags = " ".join(c.get("tags") or [])
            front = c["front"]
            img = c.get("image")
            if isinstance(img, str) and img.strip():
                front = f"{front}\n[{img.strip()}]"
            w.writerow([front, c["back"], tags])


def write_apkg(
    path: Path,
    cards: list[dict[str, Any]],
    deck_name: str,
) -> None:
    model_id = random.randrange(1 << 30, 1 << 31)
    deck_id = random.randrange(1 << 30, 1 << 31)
    model = genanki.Model(
        model_id,
        "PDF2Flashcard",
        fields=[{"name": "Front"}, {"name": "Back"}],
        templates=[
            {
                "name": "Card1",
                "qfmt": "{{Front}}",
                "afmt": "{{Front}}<hr id='answer'>{{Back}}",
            }
        ],
    )
    deck = genanki.Deck(deck_id, deck_name)
    for c in cards:
        front = c["front"]
        img = c.get("image")
        if isinstance(img, str) and img.strip():
            front = f"{front}<br><small>{img.strip()}</small>"
        note = genanki.Note(model=model, fields=[front, c["back"]])
        deck.add_note(note)
    genanki.Package(deck).write_to_file(str(path))
