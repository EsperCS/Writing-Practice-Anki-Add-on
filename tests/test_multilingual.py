import os
import json
import sys
import tempfile
import types
import unittest

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pkg = types.ModuleType("writing_practice")
pkg.__path__ = [os.path.join(root, "writing_practice")]
sys.modules.setdefault("writing_practice", pkg)

from writing_practice import ai, core, prompting


class LanguageStorage(unittest.TestCase):
    def test_settings_language_defaults_and_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = ai.AiSettings(os.path.join(tmp, "settings.json"))
            self.assertEqual(settings.load().get("writing_language"), "en")
            settings.update(writing_language="ja")
            self.assertEqual(settings.load()["writing_language"], "ja")
            settings.update(writing_language="invalid")
            self.assertEqual(settings.load()["writing_language"], "en")

    def test_draft_and_entry_keep_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = core.Store(os.path.join(tmp, "data.json"))
            store.set_draft("today", "topic", "こんにちは", language="ja")
            self.assertEqual(store.get_draft("today")["language"], "ja")
            entry = store.add_entry("today", "topic", "こんにちは", [], 0, language="ja")
            self.assertEqual(entry["language"], "ja")
            self.assertEqual(store.entries()[0]["language"], "ja")

    def test_old_data_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "data.json")
            core.write_json_atomic(path, {"entries": [{"id": 1, "text": "old"}],
                                          "draft": {"day": "today", "text": "draft"}})
            store = core.Store(path)
            self.assertEqual(core.writing_language(store.get_draft("today").get("language")), "en")
            self.assertEqual(core.writing_language(store.entries()[0].get("language")), "en")
            store.set_draft("today", "new", "text", language="fr")
            self.assertEqual(store.entries()[0]["text"], "old")


class LanguageMatching(unittest.TestCase):
    def test_exact_forms_and_boundaries(self):
        cases = [
            ("it", "città", "La CITTÀ è grande", "cittàwide"),
            ("fr", "été", "Un bel été", "météo"),
            ("ru", "кот", "Мой кот спит", "котик"),
            ("vi", "học", "Tôi HỌC bài", "họcviện"),
            ("ko", "학교", "저는 학교 갑니다", "대학교"),
            ("ja", "学校", "私は学校に行く", "私は家にいる"),
            ("zh", "学习", "我学习中文", "我喜欢中文"),
        ]
        for language, word, yes, no in cases:
            with self.subTest(language=language):
                item = core.make_item(1, "deck", word, "")
                self.assertEqual(core.used_items([item], yes, language), {1})
                self.assertEqual(core.used_items([item], no, language), set())

    def test_counts_non_latin_and_characters(self):
        self.assertEqual(core.count_words("Привет мир", "ru"), 2)
        self.assertEqual(core.count_words("你好 世界", "zh"), 4)
        self.assertEqual(core.count_words("学校へ行く", "ja"), 5)

    def test_unicode_normalization_and_card_alternatives(self):
        item = core.make_item(1, "deck", "été / hiver", "")
        self.assertEqual(core.used_items([item], "Cet e\u0301te\u0301", "fr"), {1})
        self.assertEqual(core.used_items([item], "En hiver", "fr"), {1})
        self.assertEqual(core.used_items([item], "un météo bizarre", "fr"), set())

    def test_new_languages_matching_and_counting(self):
        cases = [
            ("es", "canción", "Una canción nueva", "canciónes", 3),
            ("de", "Straße", "DIE STRASSE IST LANG", "Straßen", 4),
            ("pt", "ação", "Uma ação rápida", "ações", 3),
            ("nl", "huis", "Een groot huis", "huisje", 3),
            ("sv", "höst", "En kall höst", "höstens", 3),
            ("pl", "książka", "Dobra książka", "książkach", 2),
            ("id", "rumah", "Rumah besar", "perumahan", 2),
        ]
        for language, word, yes, no, expected_count in cases:
            with self.subTest(language=language):
                item = core.make_item(1, "deck", word, "")
                self.assertEqual(core.used_items([item], yes, language), {1})
                self.assertEqual(core.used_items([item], no, language), set())
                self.assertEqual(core.count_words(yes, language), expected_count)

    def test_turkish_dotted_and_dotless_i(self):
        istanbul = core.make_item(1, "", "İstanbul", "")
        self.assertEqual(core.used_items([istanbul], "istanbul", "tr"), {1})
        self.assertEqual(core.used_items([istanbul], "I\u0307stanbul", "tr"), {1})
        isik = core.make_item(2, "", "Işık", "")
        self.assertEqual(core.used_items([isik], "ışık", "tr"), {2})
        self.assertEqual(core.used_items([isik], "IŞIK", "tr"), {2})
        self.assertEqual(core.used_items([isik], "işik", "tr"), set())
        iki = core.make_item(3, "", "iki", "")
        self.assertEqual(core.used_items([iki], "İKİ", "tr"), {3})
        self.assertEqual(core.used_items([iki], "IKI", "tr"), set())

    def test_thai_arabic_and_hindi_scripts(self):
        self.assertEqual(core.count_words("สวัสดี ครับ", "th"), 7)
        self.assertEqual(core.used_items([core.make_item(1, "", "สวัสดี", "")], "สวัสดีครับ", "th"), {1})

        self.assertEqual(core.count_words("مَرْحَباً بِكُمْ", "ar"), 2)
        self.assertEqual(core.used_items([core.make_item(1, "", "مَرْحَباً", "")], "مَرْحَباً بِكُمْ", "ar"), {1})
        self.assertEqual(core.used_items([core.make_item(1, "", "سلام", "")], "سلامٌ", "ar"), set())

        self.assertEqual(core.count_words("मैं हिन्दी सीखता हूँ।", "hi"), 4)
        self.assertEqual(core.used_items([core.make_item(1, "", "कर", "")], "कर दो", "hi"), {1})
        self.assertEqual(core.used_items([core.make_item(1, "", "कर", "")], "करि", "hi"), set())


class FinnishMatching(unittest.TestCase):
    def test_forms(self):
        cases = {
            "talo": ("talo taloa talon talossa talossani taloissa talojen talokin talossakin taloon TALOSSA", "talous talonpoika talouden"),
            "kirja": ("kirjan kirjaa kirjassa kirjaan kirjat kirjallakin", "kirjasto kirjain kirjailija kirjoittaa"),
            "koulu": ("koulussa kouluun kouluja kouluihin", "koulutus koululainen"),
            "ihminen": ("ihmisen ihmiset ihmistä ihmisten ihmisiä ihmiseen ihmisille", "ihmetys ihmisyys"),
            "puhua": ("puhun puhut puhuu puhumme puhuvat puhui puhuin puhunut", "puhe puhelin puhuja"),
            "sanoa": ("sanon sanoo sanoi sanovat", "sana sanoma"),
            "kylä": ("kylässä kylään", "kylmä kyla"),
            "asia": ("asian asiat asiassa", "asiakas asiaton"),
            "työ": ("työ", "työtä"), "katu": ("katua katuja", "kadun katukivi"),
        }
        for word, (yes, no) in cases.items():
            item = core.make_item(1, "", word, "")
            for form in yes.split():
                with self.subTest(word=word, form=form):
                    self.assertEqual(core.used_items([item], form, "fi"), {1})
            for form in no.split():
                with self.subTest(word=word, form=form):
                    self.assertEqual(core.used_items([item], form, "fi"), set())

    def test_other_behaviour(self):
        item = core.make_item(1, "", "kylä / koti", "")
        for text in ("kyla\u0308ssa\u0308", "koti"):
            self.assertEqual(core.used_items([item], text, "fi"), {1})
        phrase = core.make_item(1, "", "hyvää päivää", "")
        self.assertEqual(core.used_items([phrase], "hyvää päivää!", "fi"), {1})
        self.assertEqual(core.used_items([phrase], "päivää hyvää", "fi"), set())
        self.assertEqual(core.count_words("Hyvää päivää!", "fi"), 2)
        with tempfile.TemporaryDirectory() as tmp:
            settings = ai.AiSettings(os.path.join(tmp, "settings.json"))
            settings.update(writing_language="fi")
            self.assertEqual(settings.load()["writing_language"], "fi")


class CzechMatching(unittest.TestCase):
    def test_inflected_forms_tick(self):
        for word, text in (("kniha", "Čtu knihu."), ("hrad", "Byl jsem u hradu."),
                           ("hrad", "před hradem"), ("kniha", "KNIHY")):
            with self.subTest(word=word, text=text):
                self.assertEqual(core.used_items([core.make_item(1, "", word, "")], text, "cs"), {1})

    def test_false_friends_do_not_tick(self):
        for word, text in (("hrad", "hradba"), ("kniha", "knihovna")):
            with self.subTest(word=word):
                self.assertEqual(core.used_items([core.make_item(1, "", word, "")], text, "cs"), set())

    def test_short_words_exact_only(self):
        item = core.make_item(1, "", "dům", "")
        self.assertEqual(core.used_items([item], "dům", "cs"), {1})
        for text in ("domu", "důmy"):
            self.assertEqual(core.used_items([item], text, "cs"), set())

    def test_diacritics_kept_and_nfc(self):
        self.assertEqual(core.used_items([core.make_item(1, "", "stát", "")], "sta\u0301tu", "cs"), {1})
        self.assertEqual(core.used_items([core.make_item(1, "", "stat", "")], "stát", "cs"), set())

    def test_phrase_exact_in_order(self):
        item = core.make_item(1, "", "mít rád", "")
        self.assertEqual(core.used_items([item], "chci mít rád hudbu", "cs"), {1})
        self.assertEqual(core.used_items([item], "rád mít", "cs"), set())

    def test_settings_accept_cs(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = ai.AiSettings(os.path.join(tmp, "settings.json"))
            settings.update(writing_language="cs")
            self.assertEqual(settings.load()["writing_language"], "cs")
        self.assertEqual(core.count_words("Čtu knihu.", "cs"), 2)


class LanguagePrompts(unittest.TestCase):
    def test_fake_transport_receives_language_consistent_grading_and_topic_requests(self):
        from writing_practice import i18n
        previous = i18n.lang()
        i18n.set_language("vi")
        try:
            sent = []

            def post(_url, _key, payload, _timeout):
                sent.append(payload)
                content = ({"overall": "ok"} if len(sent) == 1 else
                           {"topics": [{"title": "学校", "angle": "school", "words": ["学校"]}]})
                return 200, {"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}

            settings = {"api_key": "fake", "writing_language": "ja", "exam": "IELTS",
                        "profile": {"language": "en", "scoring": "criteria"}}
            items = [core.make_item(1, "D", "学校", "school")]
            ai.grade(settings, "旅行", "学校に行く", items, post=post)
            ai.suggest_topics(settings, items, post=post)
            grading, topics = (p["messages"] for p in sent)
            self.assertIn("bản viết lại và ví dụ phải bằng tiếng Nhật", grading[1]["content"])
            self.assertIn("tiếng Nhật", topics[1]["content"])
            self.assertNotIn("IELTS", str(sent))
            self.assertIn('"band"', grading[0]["content"])
        finally:
            i18n.set_language(previous)

    def test_target_language_is_explicit_for_rewrite_and_examples(self):
        settings = {"writing_language": "ja", "profile": {"language": "en"}}
        message = prompting.compose_messages(settings, "", "学校", [], core.shorten)[1]["content"]
        self.assertIn("rewrite and examples must be in Japanese", message)

    def test_conflicting_custom_prompt_gets_language_warning(self):
        from writing_practice.i18n import t
        warnings = prompting.template_warnings("Only grade English. <essay> <rules>", "ja")
        self.assertIn(t("p.warn.english_only"), warnings)
        self.assertNotIn(t("p.warn.english_only"), prompting.template_warnings(
            "Write feedback in English. <essay> <rules>", "ja"))

    def test_built_in_template_is_recognized_across_interface_languages(self):
        from writing_practice import i18n
        previous = i18n.lang()
        try:
            for interface in i18n.LANGUAGES:
                i18n.set_language(interface)
                for code in prompting.LANGUAGE_NAMES:
                    with self.subTest(interface=interface, language=code):
                        self.assertTrue(prompting.is_default_template(prompting.default_template()))
        finally:
            i18n.set_language(previous)

    def test_existing_custom_language_with_new_builtin_name_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            code = "xw-1234abcd"
            core.write_json_atomic(path, {
                "writing_language": code,
                "custom_languages": {code: {"name": "Spanish", "notes": "LATAM", "removed": False}},
            })
            settings = ai.AiSettings(path)
            loaded = settings.load()
            self.assertEqual(loaded["writing_language"], code)
            msg = prompting.compose_messages(loaded, "", "Hola", [], core.shorten)[1]["content"]
            self.assertIn("Spanish", msg)
            self.assertIn("LATAM", msg)

    def test_custom_template_is_not_mistaken_for_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = ai.AiSettings(os.path.join(tmp, "settings.json"))
            text = prompting.default_template() + "\nMy own instruction."
            settings.update(system_prompt=text, writing_language="ja")
            settings.update(writing_language="fr")
            self.assertEqual(settings.load()["system_prompt"], text)

    def test_all_languages_are_named_in_prompts(self):
        for code, name in prompting.LANGUAGE_NAMES.items():
            if code == "en":
                continue
            with self.subTest(language=code):
                settings = {"writing_language": code}
                message = prompting.compose_messages(settings, "", "text", [], core.shorten)[1]["content"]
                topic = prompting.compose_topic_messages(settings, [], "", [], core.shorten)[1]["content"]
                self.assertIn(name, message)
                self.assertIn(name, topic)

    def test_non_english_default_and_topics_do_not_use_english_exam(self):
        settings = {"writing_language": "ja", "exam": "IELTS",
                    "profile": {"scoring": "criteria"}}
        messages = prompting.compose_messages(settings, "旅行", "学校に行く", [], core.shorten)
        self.assertIn("Japanese", messages[1]["content"])
        self.assertNotIn("IELTS", str(messages))
        self.assertIn('"band"', messages[0]["content"])
        self.assertNotIn("Not English", messages[1]["content"])
        topics = prompting.compose_topic_messages(settings, [], "", [], core.shorten)
        self.assertIn("Japanese", topics[1]["content"])
        self.assertNotIn("IELTS", str(topics))
        self.assertNotIn("English title", topics[1]["content"])

    def test_custom_prompt_and_fenced_essay_survive(self):
        settings = {"writing_language": "fr", "system_prompt": "My custom instructions <essay>"}
        messages = prompting.compose_messages(settings, "sujet", "bonjour", [], core.shorten)
        self.assertIn("My custom instructions", messages[1]["content"])
        self.assertEqual(messages[1]["content"], "My custom instructions «««\nbonjour\n»»»")
        self.assertIn("«««\nbonjour\n»»»", messages[1]["content"])
        self.assertNotIn("bonjour", messages[0]["content"])

    def test_default_template_from_editor_is_still_multilingual(self):
        settings = {"writing_language": "ja", "system_prompt": prompting.default_template()}
        messages = prompting.compose_messages(settings, "", "学校", [], core.shorten)
        self.assertNotIn("Not English", messages[1]["content"])
        self.assertIn("Japanese", messages[1]["content"])

    def test_feedback_in_vietnamese_keeps_target_language_quotes(self):
        settings = {"writing_language": "ja", "profile": {"language": "vi"}}
        message = prompting.compose_messages(settings, "", "学校", [], core.shorten)[1]["content"]
        self.assertNotIn("Keep English quotes", message)
        self.assertIn("Japanese", message)

    def test_custom_exam_variable_does_not_claim_english(self):
        settings = {"writing_language": "ja", "exam": "IELTS", "system_prompt": "<exam> <essay>"}
        message = prompting.compose_messages(settings, "", "学校", [], core.shorten)[1]["content"]
        self.assertNotIn("general English", message)
        self.assertNotIn("IELTS", message)
