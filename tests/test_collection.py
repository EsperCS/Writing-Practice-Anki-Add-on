"""Runs collection.load_items against a REAL Anki collection (created in a temp dir, headless).

Needs the `anki` package (pip install anki, or Anki's own Python). Skipped when it isn't installed.
"""
import os
import sys
import tempfile
import types
import unittest

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
pkg = types.ModuleType("writing_practice")
pkg.__path__ = [os.path.join(root, "writing_practice")]
sys.modules.setdefault("writing_practice", pkg)

try:
    from anki.collection import Collection
except ImportError:  # pragma: no cover
    Collection = None

from writing_practice import collection, core  # noqa: E402


def study(col, deck_ids) -> int:
    """Answer every available card in the given decks as 'good', like real review sessions.
    Anki only serves cards of the currently selected deck, so each deck is selected in turn."""
    answered = 0
    for did in deck_ids:
        col.decks.select(did)
        while (card := col.sched.getCard()) is not None:
            card.start_timer()
            col.sched.answerCard(card, 3)
            answered += 1
    return answered


@unittest.skipUnless(Collection, "anki package not installed")
class RealCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.col = Collection(os.path.join(cls.dir.name, "collection.anki2"))
        cls.addClassCleanup(cls.dir.cleanup)  # cleanups run last-in-first-out: the collection closes first,
        cls.addClassCleanup(cls.col.close)  # and still does if setup fails halfway
        col = cls.col
        cls.deck_a = col.decks.id("English::Vocab")
        cls.deck_b = col.decks.id("Other")
        cls.deck_untouched = col.decks.id("Untouched")  # never studied

        def add(model_name, fields, deck):
            model = col.models.by_name(model_name)
            note = col.new_note(model)
            for k, v in fields.items():
                note[k] = v
            col.add_note(note, deck)
            return note

        basic = col.models.by_name("Basic")
        cls.basic_fields = [f["name"] for f in basic["flds"]]
        add("Basic", {cls.basic_fields[0]: "<b>emerge</b>[sound:a.mp3]", cls.basic_fields[1]: "to appear. A new industry began to emerge."}, cls.deck_a)
        add("Basic (and reversed card)", {cls.basic_fields[0]: "adopt", cls.basic_fields[1]: "take up"}, cls.deck_a)
        add("Cloze", {"Text": "The vase had an {{c1::intricate}} pattern.", "Back Extra": ""}, cls.deck_b)
        add("Basic", {cls.basic_fields[0]: "never studied", cls.basic_fields[1]: "stays out of the list"}, cls.deck_untouched)

        # a note type like a sentence-mining deck: Sentence | Word | Definition
        vocab = col.models.new("Sentence Vocab")
        for name in ("Sentence", "Word", "Definition"):
            col.models.add_field(vocab, col.models.new_field(name))
        tmpl = col.models.new_template("Card 1")
        tmpl["qfmt"] = "{{Sentence}}"
        tmpl["afmt"] = "{{FrontSide}}<hr>{{Word}}"
        col.models.add_template(vocab, tmpl)
        col.models.add(vocab)
        add("Sentence Vocab", {"Sentence": "Her take was way more <b>nuance</b>d than mine.", "Word": "nuanced", "Definition": "subtle, complex"}, cls.deck_a)

        # 4 notes are studied (the reversed note has 2 cards, so 5 cards); the 5th note is left alone
        # (new cards re-enter the learning queue, so Anki serves each of them more than once)
        cls.answers = study(col, [cls.deck_a, cls.deck_b])
        assert cls.answers >= 5, cls.answers

    def test_only_studied_notes_and_one_item_per_note(self):
        items = collection.load_items(self.col, "reviewed")
        fronts = sorted(i.front for i in items)
        self.assertNotIn("never studied", fronts)
        self.assertEqual(len({i.nid for i in items}), len(items))  # the reversed note counts once
        self.assertIn("adopt", fronts)
        self.assertEqual(collection.studied_today(self.col), len(items))

    def test_markup_and_audio_are_stripped(self):
        item = next(i for i in collection.load_items(self.col) if i.front == "emerge")
        self.assertEqual(item.front, "emerge")
        self.assertTrue(item.back.startswith("to appear."))
        self.assertNotIn("<", item.front + item.back)
        self.assertNotIn("[sound", item.front + item.back)

    def test_cloze_note_uses_the_hidden_text_as_the_word(self):
        item = next(i for i in collection.load_items(self.col) if i.front == "intricate")
        self.assertIn("[...]", item.back)

    def _book_one_collection(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        col = Collection(os.path.join(directory.name, "collection.anki2"))
        self.addCleanup(col.close)
        model = col.models.by_name("Cloze")
        model["name"] = "4000Book1"
        col.models.rename_field(model, model["flds"][0], "Explanation")
        for name in ("№", "Keyword", "Short Vietnamese"):
            col.models.add_field(model, col.models.new_field(name))
        col.models.reposition_field(model, model["flds"][2], 0)
        col.models.update_dict(model)
        deck = col.decks.id("Book 1::Unit 02")
        note = col.new_note(model)
        note["№"] = "21"
        note["Keyword"] = "adventure"
        note["Short Vietnamese"] = "phiêu lưu, mạo hiểm"
        note["Explanation"] = "An {{c1::adventure}} is exciting. It was an {{c1::adventure}}."
        col.add_note(note, deck)
        self.assertGreater(study(col, [deck]), 0)
        return col

    def test_cloze_default_uses_the_template_field_and_meaning_field(self):
        items = collection.load_items(self._book_one_collection())
        self.assertEqual([(i.front, i.back) for i in items], [("adventure", "phiêu lưu, mạo hiểm")])

    def test_destination_ipa_second_field_selects_short_meaning(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        col = Collection(os.path.join(directory.name, "collection.anki2"))
        self.addCleanup(col.close)
        model = col.models.new("DESTINATION C1&C2")
        for name in ("Word", "IPA", "Short Vietnamese", "Full Vietnamese"):
            col.models.add_field(model, col.models.new_field(name))
        tmpl = col.models.new_template("Card 1")
        tmpl["qfmt"] = "{{Word}}"
        tmpl["afmt"] = "{{FrontSide}}<hr>{{Short Vietnamese}}"
        col.models.add_template(model, tmpl)
        col.models.add(model)
        deck = col.decks.id("Destination::Unit 1")
        note = col.new_note(model)
        note["Word"] = "abundant"
        note["IPA"] = "/əˈbʌndənt/"
        note["Short Vietnamese"] = "dồi dào"
        note["Full Vietnamese"] = "<p>rất nhiều, dồi dào, phong phú trong tự nhiên</p>"
        col.add_note(note, deck)
        self.assertGreater(study(col, [deck]), 0)
        items = collection.load_items(col)
        self.assertEqual([(i.front, i.back) for i in items], [("abundant", "dồi dào")])
        mapped = collection.load_items(col, field_map={"DESTINATION C1&C2": ["Word", "Full Vietnamese"]})
        self.assertEqual([(i.front, i.back) for i in mapped], [("abundant", "rất nhiều, dồi dào, phong phú trong tự nhiên")])

    def test_cloze_note_honors_explicit_word_and_meaning_fields(self):
        col = self._book_one_collection()
        items = collection.load_items(col, field_map={"4000Book1": ["Keyword", "Short Vietnamese"]})
        self.assertEqual([(i.front, i.back) for i in items], [("adventure", "phiêu lưu, mạo hiểm")])

    def test_decks_are_reported_by_full_name(self):
        items = {i.front: i.deck for i in collection.load_items(self.col)}
        self.assertEqual(items["emerge"], "English::Vocab")
        self.assertEqual(items["intricate"], "Other")

    def test_default_uses_the_first_two_fields_and_the_field_map_fixes_other_note_types(self):
        default = next(i for i in collection.load_items(self.col) if "nuance" in i.front)
        self.assertIn("take was way more", default.front)  # first field = the sentence
        mapped = collection.load_items(self.col, "reviewed", {"Sentence Vocab": ["Word", "Definition"]})
        item = next(i for i in mapped if i.front == "nuanced")
        self.assertEqual(item.back, "subtle, complex")

    def test_a_field_map_naming_missing_fields_falls_back_safely(self):
        items = collection.load_items(self.col, "reviewed", {"Sentence Vocab": ["Nope", "Gone"], "Basic": ["x"]})
        self.assertIn("emerge", [i.front for i in items])

    def test_new_cards_mode(self):
        items = collection.load_items(self.col, "new")
        self.assertIn("emerge", [i.front for i in items])  # everything studied today was introduced today

    def test_expanded_study_period_modes(self):
        self.assertEqual(collection.search_for("reviewed"), "rated:1")
        self.assertEqual(collection.search_for("new"), "introduced:1")
        self.assertEqual(collection.search_for("recent_3"), "rated:3")
        self.assertEqual(collection.search_for("recent_7"), "rated:7")
        self.assertEqual(collection.search_for("learning"), "is:learn")
        for mode in ("recent_3", "recent_7"):
            items = collection.load_items(self.col, mode)
            self.assertIn("emerge", [i.front for i in items])
            self.assertEqual(len({i.nid for i in items}), len(items))

        # A card answered once with 'Again' or 'Good' stays in the learning queue (is:learn)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        col = Collection(os.path.join(directory.name, "collection.anki2"))
        self.addCleanup(col.close)
        deck = col.decks.id("LearningDeck")
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"] = "learning_word"
        note["Back"] = "đang học"
        col.add_note(note, deck)
        col.decks.select(deck)
        card = col.sched.getCard()
        self.assertIsNotNone(card)
        card.start_timer()
        col.sched.answerCard(card, 1)  # Again -> stays in learning
        items = collection.load_items(col, "learning")
        self.assertEqual([(i.front, i.back) for i in items], [("learning_word", "đang học")])

    def test_matching_works_on_real_data(self):
        items = collection.load_items(self.col, "reviewed", {"Sentence Vocab": ["Word", "Definition"]})
        used = core.used_items(items, "The new factory began to emerge and I adopted a nuanced view.")
        self.assertEqual({i.front for i in items if i.nid in used}, {"emerge", "adopt", "nuanced"})

    def test_note_types_for_the_settings_dialog(self):
        types_ = collection.note_types(self.col)
        self.assertEqual(types_["Sentence Vocab"], ["Sentence", "Word", "Definition"])
        self.assertIn("Cloze", types_)

    def test_nothing_is_modified(self):
        before = self.col.db.scalar("select max(mod) from cards"), self.col.db.scalar("select count() from revlog")
        collection.load_items(self.col, "reviewed")
        collection.studied_today(self.col)
        after = self.col.db.scalar("select max(mod) from cards"), self.col.db.scalar("select count() from revlog")
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
