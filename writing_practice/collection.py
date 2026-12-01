"""Reads today's vocabulary from an Anki collection. Read-only: never edits cards or scheduling.

Takes any object with Anki's `Collection` API (find_cards / find_notes / get_card / decks), so it can be
tested against a real temporary collection without opening Anki's GUI.
"""
from __future__ import annotations

from . import core


_MODE_QUERIES = {
    "reviewed": "rated:1",
    "new": "introduced:1",
    "recent_3": "rated:3",
    "recent_7": "rated:7",
    "learning": "is:learn",
}


def search_for(mode: str) -> str:
    return _MODE_QUERIES.get(mode, "rated:1")


def studied_today(col) -> int:
    """How many distinct notes were reviewed today (drives the 'practise writing?' prompt)."""
    return len(col.find_notes("rated:1"))


def load_items(col, mode: str = "reviewed", field_map: dict | None = None) -> list[core.VocabItem]:
    """One item per note matching `mode`. `field_map` = {note type name: [word field, meaning field]};
    unmapped cloze notes use the template's hidden text (and any dedicated meaning field), and other
    notes use their first field plus a smart default meaning field."""
    field_map = field_map or {}
    rows = []
    cloze_fields = {}
    for cid in col.find_cards(search_for(mode)):
        card = col.get_card(cid)
        note = card.note()
        ntype = note.note_type()
        by_name = dict(note.items())
        order = [f["name"] for f in ntype["flds"]]
        mid = ntype["id"]
        if ntype.get("type") == 1 and mid not in cloze_fields:
            cloze_fields[mid] = [order[i] for i in col.models.cloze_fields(mid)]
        front, back = core.pick_fields(by_name, order, field_map.get(ntype["name"]), cloze_fields=cloze_fields.get(mid))
        deck = col.decks.name(card.odid or card.did)
        rows.append((note.id, deck, front, back))
    return core.dedupe_by_note(rows)


def note_types(col) -> dict[str, list[str]]:
    """{note type name: [field names]} for the settings dialog."""
    return {nt["name"]: [f["name"] for f in nt["flds"]] for nt in col.models.all()}
