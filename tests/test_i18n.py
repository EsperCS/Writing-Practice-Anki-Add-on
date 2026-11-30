import os
import re
import string
import sys
import types
import unittest

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
pkg = types.ModuleType("writing_practice")
pkg.__path__ = [os.path.join(root, "writing_practice")]
sys.modules.setdefault("writing_practice", pkg)

from writing_practice import i18n, prompting as P  # noqa: E402
from writing_practice.strings import STRINGS  # noqa: E402

VIETNAMESE = re.compile("[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]", re.I)
SRC = os.path.join(root, "writing_practice")


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def tearDownModule():
    i18n.set_language("en")


class Catalog(unittest.TestCase):
    def test_every_key_has_both_languages(self):
        for key, pair in STRINGS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(pair[0].strip() and pair[1].strip(), key)

    def test_both_languages_use_the_same_placeholders(self):
        for key, (en, vi) in STRINGS.items():
            self.assertEqual(fields(en), fields(vi), key)

    def test_english_strings_contain_no_vietnamese(self):
        for key, (en, _vi) in STRINGS.items():
            if key in ("sample.topic_cs", "sample.essay_cs", "sample.topic_fi", "sample.essay_fi"):
                continue  # Czech samples intentionally contain non-English characters.
            en = en.replace("Psaní", "").replace("écrite", "")
            self.assertIsNone(VIETNAMESE.search(en), f"{key}: {en[:60]}")

    def test_vietnamese_strings_are_really_translated_where_expected(self):
        # these have to differ; a copy-paste would leave Vietnamese users with English text
        for key in ("main.history", "set.tab_style", "p.template", "p.rules.none", "err.auth", "fb.vocab",
                    *(f"p.lang.{code}" for code in P.LANGUAGE_NAMES)):
            self.assertNotEqual(STRINGS[key][0], STRINGS[key][1], key)

    def test_prompt_variables_survive_translation(self):
        en, vi = STRINGS["p.template"]
        self.assertEqual(set(P.VAR_RE.findall(en)), set(P.VARIABLES))
        self.assertEqual(set(P.VAR_RE.findall(vi)), set(P.VARIABLES))

    def test_every_literal_key_used_in_the_code_exists(self):
        used = set()
        for name in os.listdir(SRC):
            if name.endswith(".py") and name != "strings.py":
                with open(os.path.join(SRC, name), encoding="utf-8") as f:
                    used |= set(re.findall(r"""\bt\(\s*["']([a-z_]+\.[a-z0-9_.]+)["']""", f.read()))
        self.assertTrue(len(used) > 100)
        self.assertEqual(sorted(k for k in used if k not in STRINGS), [])

    def test_every_dynamically_built_key_exists(self):
        keys = []
        for option, values in P.OPTIONS.items():
            keys += [f"opt.{option}"] + [f"opt.{option}.{v}" for v in values]
        keys += [f"sec.{s}" for s in P.SECTION_KEYS]
        keys += [f"preset.{i}" for i in P.BUILTIN_IDS]
        keys += [f"verdict.{v}" for v in ("correct", "inaccurate", "unused")]
        keys += [f"var.{v}" for v in P.VARIABLES]
        keys += [f"p.rules.strict.{v}" for v in P.OPTIONS["strictness"]]
        keys += [f"p.rules.lang.{v}" for v in P.OPTIONS["language"]]
        keys += [f"p.angle.{v}" for v in P.OPTIONS["language"]]
        keys += [f"p.rules.detail.{v}" for v in P.OPTIONS["detail"]]
        keys += [f"p.rules.rewrite.{v}" for v in P.OPTIONS["rewrite"]]
        keys += [f"p.exam.{e}" for e in ("ielts", "toeic", "toefl", "vstep", "cambridge")]
        keys += [f"p.topic.style.{e}" for e in ("ielts", "toeic", "toefl", "vstep", "cambridge", "default")]
        keys += [f"p.crit.{i}" for i in range(1, 5)]
        self.assertEqual([k for k in keys if k not in STRINGS], [])


class Switching(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_t_follows_the_language(self):
        i18n.set_language("en")
        self.assertEqual(i18n.t("main.history"), "Past writings")
        i18n.set_language("vi")
        self.assertEqual(i18n.t("main.history"), "Bài đã viết")
        self.assertEqual(i18n.t("main.progress", used=1, total=2, goal="", words=3), "Đã dùng 1/2 từ  ·  3 chữ")

    def test_unknown_language_and_unknown_key_are_safe(self):
        i18n.set_language("fr")
        self.assertEqual(i18n.lang(), "en")
        self.assertEqual(i18n.t("no.such.key"), "no.such.key")

    def test_formatting_only_happens_with_arguments(self):
        i18n.set_language("en")
        self.assertIn("{", i18n.t("main.goal"))  # untouched template when no kwargs are given
        self.assertEqual(i18n.t("main.goal", done=1, total=2), "  ·  🎯 1/2")

    def test_resolve_auto_follows_anki(self):
        self.assertEqual(i18n.resolve("auto", "vi"), "vi")
        self.assertEqual(i18n.resolve("auto", "VI_VN"), "vi")
        for anki_lang in ("en", "en_GB", "de", "zh_CN", "", None):
            self.assertEqual(i18n.resolve("auto", anki_lang), "en")
        self.assertEqual(i18n.resolve("en", "vi"), "en")  # an explicit choice beats Anki's language
        self.assertEqual(i18n.resolve("vi", "en"), "vi")
        self.assertEqual(i18n.resolve("garbage", "vi"), "vi")


if __name__ == "__main__":
    unittest.main()
