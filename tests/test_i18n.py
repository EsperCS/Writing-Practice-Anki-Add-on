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

from writing_practice import core, i18n, prompting as P  # noqa: E402
from writing_practice.strings import LEGACY_ONLY_KEYS, LOCALES, SAMPLE_KEYS, STRINGS, UI_LANGUAGES  # noqa: E402

VIETNAMESE = re.compile("[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]", re.I)
SRC = os.path.join(root, "writing_practice")
_FOREIGN_EXAM_TERMS = ("Psaní", "écrite", "Expresión", "interacción", "Produção", "Interação")


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def tearDownModule():
    i18n.set_language("en")


class Catalog(unittest.TestCase):
    def test_every_locale_has_required_keys(self):
        required = set(LOCALES["en"]) - LEGACY_ONLY_KEYS - SAMPLE_KEYS
        self.assertEqual(set(LOCALES), {code for code, _ in UI_LANGUAGES})
        for code, loc in LOCALES.items():
            expected = set(LOCALES["en"]) if code in ("en", "vi") else required
            self.assertEqual(set(loc), expected, code)
            for key, text in loc.items():
                self.assertTrue(text.strip(), (code, key))
        for key, pair in STRINGS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(pair[0].strip() and pair[1].strip(), key)

    def test_all_locales_use_the_same_placeholders(self):
        for code, loc in LOCALES.items():
            for key, text in loc.items():
                self.assertEqual(fields(text), fields(LOCALES["en"][key]), (code, key))

    def test_english_strings_contain_no_vietnamese(self):
        for key, en in LOCALES["en"].items():
            if key in SAMPLE_KEYS:
                continue  # Sample essays/topics intentionally stay in their target language.
            for term in _FOREIGN_EXAM_TERMS:
                en = en.replace(term, "")
            self.assertIsNone(VIETNAMESE.search(en), f"{key}: {en[:60]}")

    def test_non_english_locales_are_really_translated_where_expected(self):
        # These have to differ from English so users do not get untranslated English UI/prompts.
        keys = (
            "main.history", "set.tab_style", "p.template", "p.rules.none", "err.auth", "fb.vocab",
            *(f"p.lang.{code}" for code in P.LANGUAGE_NAMES),
        )
        for code, loc in LOCALES.items():
            if code == "en":
                continue
            for key in keys:
                self.assertNotEqual(loc[key], LOCALES["en"][key], (code, key))

    def test_prompt_variables_and_contract_survive_translation(self):
        for code, loc in LOCALES.items():
            tpl = loc["p.template"]
            self.assertEqual(set(P.VAR_RE.findall(tpl)), set(P.VARIABLES), code)
            self.assertIn("correct", tpl, code)
            self.assertIn("inaccurate", tpl, code)
            self.assertEqual(loc["p.copy_footer_en"], LOCALES["en"]["p.copy_footer_en"], code)

    def test_every_literal_key_used_in_the_code_exists(self):
        used = set()
        for name in os.listdir(SRC):
            if name.endswith(".py") and name != "strings.py":
                with open(os.path.join(SRC, name), encoding="utf-8") as f:
                    used |= set(re.findall(r"""\bt\(\s*["']([a-z_]+\.[a-z0-9_.]+)["']""", f.read()))
        self.assertTrue(len(used) > 100)
        self.assertEqual(sorted(k for k in used if k not in LOCALES["en"]), [])

    def test_every_dynamically_built_key_exists(self):
        keys = []
        for option, values in P.OPTIONS.items():
            keys.append(f"opt.{option}")
            for v in values:
                if option == "language" and v in core.LANGUAGES:
                    keys.append(f"language.{v}")
                else:
                    keys.append(f"opt.{option}.{v}")
        keys += [f"language.{code}" for code in core.LANGUAGES]
        keys += [f"p.lang.{code}" for code in core.LANGUAGES]
        keys += [f"sec.{s}" for s in P.SECTION_KEYS]
        keys += [f"preset.{i}" for i in P.BUILTIN_IDS]
        keys += [f"verdict.{v}" for v in ("correct", "inaccurate", "unused")]
        keys += [f"var.{v}" for v in P.VARIABLES]
        keys += [f"p.rules.strict.{v}" for v in P.OPTIONS["strictness"]]
        keys += ["p.rules.lang.same", "p.rules.lang.other", "p.rules.lang.both"]
        keys += ["p.angle.single", "p.angle.both"]
        keys += [f"p.rules.detail.{v}" for v in P.OPTIONS["detail"]]
        keys += [f"p.rules.rewrite.{v}" for v in P.OPTIONS["rewrite"]]
        exam_keys = sorted({info[1] for info in P._EXAMS.values()})
        keys += [f"p.exam.{e}" for e in exam_keys]
        keys += [f"p.topic.style.{e}" for e in [*exam_keys, "default"]]
        keys += [f"p.crit.{i}" for i in range(1, 5)]
        self.assertEqual([k for k in keys if k not in LOCALES["en"]], [])


class Switching(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_t_follows_the_language(self):
        i18n.set_language("en")
        self.assertEqual(i18n.t("main.history"), "Past writings")
        i18n.set_language("vi")
        self.assertEqual(i18n.t("main.history"), "Bài đã viết")
        self.assertEqual(i18n.t("main.progress", used=1, total=2, goal="", words=3), "Đã dùng 1/2 từ  ·  3 chữ")
        for code in i18n.LANGUAGES:
            i18n.set_language(code)
            self.assertEqual(i18n.t("main.history"), LOCALES[code]["main.history"])

    def test_unknown_language_and_unknown_key_are_safe(self):
        i18n.set_language("xx")
        self.assertEqual(i18n.lang(), "en")
        self.assertEqual(i18n.t("no.such.key"), "no.such.key")

    def test_formatting_only_happens_with_arguments(self):
        i18n.set_language("en")
        self.assertIn("{", i18n.t("main.goal"))  # untouched template when no kwargs are given
        self.assertEqual(i18n.t("main.goal", done=1, total=2), "  ·  🎯 1/2")

    def test_resolve_auto_follows_anki(self):
        cases = {
            "vi": "vi", "VI_VN": "vi",
            "es": "es", "es_MX": "es", "es-AR": "es",
            "de": "de", "de_AT": "de", "de-CH": "de",
            "fr": "fr", "fr_CA": "fr",
            "zh": "zh_CN", "zh_CN": "zh_CN", "zh-Hans": "zh_CN", "zh_SG": "zh_CN",
            "ja": "ja", "ja_JP": "ja",
            "zh_TW": "en", "zh_HK": "en", "zh-Hant": "en",
            "en": "en", "en_GB": "en", "pt_BR": "en", "ko": "en", "xx": "en", "": "en", None: "en",
        }
        for anki_lang, expected in cases.items():
            with self.subTest(anki_lang=anki_lang):
                self.assertEqual(i18n.resolve("auto", anki_lang), expected)
        self.assertEqual(i18n.resolve("en", "vi"), "en")  # an explicit choice beats Anki's language
        self.assertEqual(i18n.resolve("vi", "en"), "vi")
        self.assertEqual(i18n.resolve("ja", "de"), "ja")
        self.assertEqual(i18n.resolve("garbage", "vi"), "vi")


if __name__ == "__main__":
    unittest.main()
