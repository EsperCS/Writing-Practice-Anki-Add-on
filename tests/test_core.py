import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "writing_practice"))

import core  # noqa: E402


def item(front, back="nghĩa", nid=1):
    return core.make_item(nid, "Deck", front, back)


class CleanHtml(unittest.TestCase):
    def test_strips_markup_and_sound(self):
        raw = "<div><b>Hello</b>&nbsp;world[sound:a.mp3]</div><br>again &amp; more"
        self.assertEqual(core.clean_html(raw), "Hello world again & more")

    def test_empty(self):
        self.assertEqual(core.clean_html(""), "")
        self.assertEqual(core.clean_html(None), "")


class Stem(unittest.TestCase):
    def test_inflections_share_a_stem(self):
        groups = [
            ["analyze", "analyzed", "analyzing", "analyzes"],
            ["study", "studies", "studied"],
            ["run", "running"],
            ["make", "making"],
            ["give", "gave", "given", "giving"],
        ]
        for g in groups:
            self.assertEqual(len({core.stem(w) for w in g}), 1, g)

    def test_different_words_differ(self):
        self.assertNotEqual(core.stem("bring"), core.stem("brine"))
        self.assertNotEqual(core.stem("art"), core.stem("arch"))


class Variants(unittest.TestCase):
    def test_alternatives_and_pos_tag(self):
        v = core.build_variants("analyse / analyze (v)")
        self.assertEqual(len(v), 2)

    def test_placeholders_dropped(self):
        self.assertEqual(core.build_variants("give sb/sth up"), [[core.stem("give"), "up"]])

    def test_empty_front(self):
        self.assertEqual(core.build_variants("<br>"), [])


class UsedItems(unittest.TestCase):
    def test_single_word_inflected(self):
        its = [item("analyze", nid=1), item("brief", nid=2)]
        self.assertEqual(core.used_items(its, "I analyzed the data."), {1})

    def test_phrase_with_gap(self):
        its = [item("give sb/sth up", nid=1)]
        self.assertEqual(core.used_items(its, "He gave it up quickly."), {1})
        self.assertEqual(core.used_items(its, "She gave her old phone to a friend."), set())

    def test_phrase_order_matters(self):
        its = [item("look up", nid=1)]
        self.assertEqual(core.used_items(its, "Up he looked."), set())

    def test_alternative_spelling(self):
        its = [item("analyse / analyze", nid=1)]
        self.assertEqual(core.used_items(its, "We analyse it."), {1})
        self.assertEqual(core.used_items(its, "We analyze it."), {1})

    def test_empty_text(self):
        self.assertEqual(core.used_items([item("word")], ""), set())


class FieldPicking(unittest.TestCase):
    def test_mapping_used_when_fields_exist(self):
        f = {"Front": "A sentence.", "Back": "nuanced", "Definition": "subtle"}
        self.assertEqual(core.pick_fields(f, list(f), ["Back", "Definition"]), ("nuanced", "subtle"))

    def test_fallback_to_first_two_fields(self):
        f = {"Mặt trước": "cat", "Mặt sau": "mèo"}
        self.assertEqual(core.pick_fields(f, list(f), None), ("cat", "mèo"))
        self.assertEqual(core.pick_fields(f, list(f), ["Nope", "Missing"]), ("cat", "mèo"))

    def test_single_field_note(self):
        self.assertEqual(core.pick_fields({"A": "x"}, ["A"], None), ("x", ""))

    def test_cloze(self):
        word, ctx = core.split_cloze("The {{c1::cat}} sat on the {{c2::mat::a rug}}.")
        self.assertEqual(word, "cat, mat")
        self.assertEqual(ctx, "The [...] sat on the [...].")

    def test_ipa_or_empty_second_field_prefers_concise_meaning(self):
        fields = {
            "Word": "abundant",
            "IPA": "/əˈbʌndənt/",
            "Full Vietnamese": "<p>rất nhiều, dồi dào, phong phú trong tự nhiên và đời sống</p>",
            "Short Vietnamese": "dồi dào",
        }
        self.assertEqual(
            core.pick_fields(fields, list(fields), None),
            ("abundant", "dồi dào"),
        )
        # Explicit field_map always takes precedence
        self.assertEqual(
            core.pick_fields(fields, list(fields), ["Word", "IPA"]),
            ("abundant", "/əˈbʌndənt/"),
        )

    def test_non_meaning_second_field_fallbacks(self):
        # Bracketed/slash IPA value even with generic field name
        f1 = {"Word": "cat", "Extra": "[kæt]", "Meaning": "mèo"}
        self.assertEqual(core.pick_fields(f1, list(f1), None), ("cat", "mèo"))

        # Empty after clean_html -> falls back to first non-phonetic/non-media text field
        f2 = {"Word": "dog", "Audio": "[sound:dog.mp3]<br>", "Notes": "domestic animal"}
        self.assertEqual(core.pick_fields(f2, list(f2), None), ("dog", "domestic animal"))

        # No better field exists -> keeps order[1]
        f3 = {"Word": "bird", "IPA": "/bɜːd/", "Image": ""}
        self.assertEqual(core.pick_fields(f3, list(f3), None), ("bird", "/bɜːd/"))

    def test_cloze_meaning_field_and_standard_cloze_context(self):
        # Dedicated meaning field on cloze note
        book = {
            "№": "21",
            "Keyword": "adventure",
            "Short Vietnamese": "phiêu lưu",
            "Explanation": "An {{c1::adventure}} is exciting.",
        }
        self.assertEqual(
            core.pick_fields(book, list(book), None, cloze_fields=["Explanation"]),
            ("adventure", "phiêu lưu"),
        )
        # Empty dedicated meaning field falls back to [...] context
        book_empty = dict(book, **{"Short Vietnamese": "  "})
        self.assertEqual(
            core.pick_fields(book_empty, list(book_empty), None, cloze_fields=["Explanation"]),
            ("adventure", "An [...] is exciting."),
        )
        # Standard Anki Cloze with Back Extra keeps [...] context
        std = {"Text": "The {{c1::cat}} sat.", "Back Extra": "extra note"}
        self.assertEqual(
            core.pick_fields(std, list(std), None, cloze_fields=["Text"]),
            ("cat", "The [...] sat."),
        )


class Dedupe(unittest.TestCase):
    def test_one_item_per_note_and_drops_empty(self):
        rows = [(1, "D", "<b>cat</b>", "mèo"), (1, "D", "mèo", "cat"), (2, "D", " ", "x")]
        out = core.dedupe_by_note(rows)
        self.assertEqual([i.front for i in out], ["cat"])


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = core.Store(os.path.join(self.dir.name, "user_files", "data.json"))

    def tearDown(self):
        self.dir.cleanup()

    def test_draft_roundtrip_is_per_day(self):
        self.store.set_draft("2026-11-22", "travel", "Hello")
        self.assertEqual(self.store.get_draft("2026-11-22")["text"], "Hello")
        self.assertEqual(self.store.get_draft("2026-11-23"), {})
        self.store.clear_draft()
        self.assertEqual(self.store.get_draft("2026-11-22"), {})

    def test_entries_saved_in_the_same_millisecond_get_distinct_ids(self):
        from unittest import mock
        with mock.patch.object(core.time, "time", return_value=1000.0):
            a = self.store.add_entry("d", "a", "one", [], 0)
            b = self.store.add_entry("d", "b", "two", [], 0)
        self.assertGreater(b["id"], a["id"])
        self.store.delete_entry(a["id"])
        self.assertEqual([e["topic"] for e in self.store.entries()], ["b"])

    def test_entries_newest_first_and_delete(self):
        a = self.store.add_entry("2026-11-21", "a", "one two", ["x"], 3)
        b = self.store.add_entry("2026-11-22", "b", "three", [], 3)
        ids = [e["id"] for e in self.store.entries()]
        self.assertEqual(ids[0] >= ids[1], True)
        self.assertEqual(self.store.entries()[0]["words"] in (1, 2), True)
        self.store.delete_entry(a["id"])
        self.assertEqual([e["id"] for e in self.store.entries()], [b["id"]])

    def test_graded_text_is_optional_and_can_be_removed(self):
        entry = self.store.add_entry("d", "topic", "edited", ["word"], 1,
                                     {"overall": "ok"}, graded_text="original")
        self.assertEqual(entry["graded_text"], "original")
        self.assertEqual(self.store.entries()[0]["graded_text"], "original")
        self.assertTrue(self.store.update_entry(entry["id"], graded_text=None))
        stored = self.store.entries()[0]
        self.assertNotIn("graded_text", stored)
        self.assertEqual(stored, {k: v for k, v in entry.items() if k != "graded_text"})
        other = self.store.add_entry("d", "topic", "text", [], 0)
        self.assertNotIn("graded_text", other)

    def test_corrupt_file_does_not_crash(self):
        os.makedirs(os.path.dirname(self.store.path))
        with open(self.store.path, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(self.store.entries(), [])
        self.store.add_entry("d", "t", "x", [], 0)
        self.assertEqual(len(self.store.entries()), 1)


if __name__ == "__main__":
    unittest.main()
