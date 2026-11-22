"""Reads today's vocabulary from an Anki collection. Read-only: never edits cards or scheduling.

Takes any object with Anki's `Collection` API (find_cards / find_notes / get_card / decks), so it can be
tested against a real temporary collection without opening Anki's GUI.
"""
from __future__ import annotations

from . import core


def search_for(mode: str) -> str:
    return "introduced:1" if mode == "new" else "rated:1"


def studied_today(col) -> int:
    """How many distinct notes were reviewed today (drives the 'practise writing?' prompt)."""
    return len(col.find_notes("rated:1"))


def load_items(col, mode: str = "reviewed", field_map: dict | None = None) -> list[core.VocabItem]:
    """One item per note studied today. `field_map` = {note type name: [word field, meaning field]};
    note types not in it use their first two fields, and cloze notes use the hidden text as the word."""
    field_map = field_map or {}
    rows = []
    for cid in col.find_cards(search_for(mode)):
        card = col.get_card(cid)
        note = card.note()
        ntype = note.note_type()
        by_name = dict(note.items())
        order = [f["name"] for f in ntype["flds"]]
        front, back = core.pick_fields(by_name, order, field_map.get(ntype["name"]))
        if ntype.get("type") == 1:  # cloze note type: the cloze answers are the words
            front, back = core.split_cloze(front)
        deck = col.decks.name(card.odid or card.did)
        rows.append((note.id, deck, front, back))
    return core.dedupe_by_note(rows)


def note_types(col) -> dict[str, list[str]]:
    """{note type name: [field names]} for the settings dialog."""
    return {nt["name"]: [f["name"] for f in nt["flds"]] for nt in col.models.all()}
