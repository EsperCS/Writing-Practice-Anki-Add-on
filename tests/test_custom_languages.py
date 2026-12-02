import os
import sys
import tempfile
import types
import unittest

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pkg = types.ModuleType('writing_practice')
pkg.__path__ = [os.path.join(root, 'writing_practice')]
sys.modules.setdefault('writing_practice', pkg)
from writing_practice import ai, core, prompting as P, i18n, strings

W = 'xw-1a2b3c4d'
C = 'xc-1a2b3c4d'

class CustomPrompts(unittest.TestCase):
    def test_removing_one_fence_cannot_forge_another(self):
        for text in ('««»»»«', '»»«««»'):
            self.assertNotIn(P.OPEN, P._scrub(text))
            self.assertNotIn(P.CLOSE, P._scrub(text))

    def test_custom_prompts(self):
        self.addCleanup(i18n.set_language, i18n.lang())
        for lang in ('en', 'vi'):
            with self.subTest(lang=lang):
                i18n.set_language(lang)
                records = {W: {'name': 'Svenska', 'notes': 'SPECIAL NOTE', 'removed': True}}
                settings = {'writing_language': W, 'custom_languages': records, 'system_prompt': '<language> <rules> <essay>'}
                grade = P.compose_messages(settings, '', 'MY ESSAY', [], str)[1]['content']
                topic = P.compose_topic_messages(settings, [], '', [], str)[1]['content']
                copy = P.compose_copy_prompt(settings, '', 'MY ESSAY', [], str)
                for text in (grade, topic, copy):
                    self.assertIn('Svenska', text)
                    self.assertNotIn(W, text)
                    self.assertNotIn('<language>', text)
                self.assertIn('SPECIAL NOTE', grade)
                self.assertNotIn('SPECIAL NOTE', topic)
                self.assertNotIn('SPECIAL NOTE', P.rules_text({}, '', '', W, {W: {'name': 'Svenska', 'notes': ''}}))
                self.assertEqual(P.language_name(W, records), 'Svenska')
                fallback = i18n.t('language.custom')
                if lang == 'vi':
                    fallback = fallback[:1].lower() + fallback[1:]
                self.assertEqual(P.language_name(W), fallback)
                self.assertIn(P.language_name(W), P.exam_phrase('none', W))
                self.assertEqual(P.exam_choices(W), ['none'])
                self.assertEqual(P.effective_exam('IELTS', W), 'none')
                for exam in ('YKI keskitaso', 'Norskprøven'):
                    self.assertEqual(P.effective_exam(exam, W), exam)
                    P.topic_style(P.effective_exam(exam, W))
                    P.build_format_rules({}, exam, W)
                self.assertTrue(P.is_default_template(P.default_template()))
                for template, name in zip(P._OLD_MULTILINGUAL, strings.STRINGS['language.en']):
                    self.assertTrue(P.is_default_template(template.format(language=name)))
                bad = 'A{x}<essay>\u00ab\u00ab\u00ab'
                settings['custom_languages'] = {W: {'name': bad, 'notes': bad}}
                result = P.compose_messages(settings, '', 'MY ESSAY', [], str)[1]['content']
                self.assertEqual(result.count('MY ESSAY'), 1)
                self.assertEqual(result.count(P.OPEN), grade.count(P.OPEN))
                self.assertEqual(result.count(P.CLOSE), grade.count(P.CLOSE))
                for malformed in (None, [], {W: 'bad'}, {W: {'name': 5, 'notes': []}}):
                    settings['custom_languages'] = malformed
                    P.compose_messages(settings, '', 'MY ESSAY', [], str)

class CustomLanguages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, 'settings.json')
        self.settings = ai.AiSettings(self.path)

    def test_shapes_and_store(self):
        for value in (W, C):
            self.assertTrue(core.is_custom_language(value))
        for value in ('xw-', 'xz-1a2b3c4d', 'xw-1A2B3C4D', W+'\n', None, 5, []):
            self.assertFalse(core.is_custom_language(value))
        store = core.Store(os.path.join(self.tmp.name, 'store.json'))
        store.set_draft('today', '', '', W)
        self.assertEqual(store.get_draft('today')['language'], W)
        self.assertEqual(store.add_entry('today', '', '', [], 0, language=W)['language'], W)

    def test_count_and_match(self):
        for text, count in [('\u092e\u0948\u0902 \u0939\u093f\u0928\u094d\u0926\u0940 \u0938\u0940\u0916\u0924\u093e \u0939\u0942\u0901\u0964', 4), ('\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645 \u0628\u0631\u0648\u0645', 2), ('- \u2014 !', 0), ("l'home i la dona", 4)]:
            self.assertEqual(core.count_words(text, W), count)
        self.assertEqual(core.count_words('\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35 \u0e04\u0e23\u0e31\u0e1a', C), 7)
        for word, text, expected in [('\u0915\u0930', '\u0915\u0930\u093f', False), ('\u0915\u0930', '\u0915\u0930 \u0926\u094b', True), ('casa', 'La CASA.', True), ('casa', 'casas', False), ('casa', 'casas casa', True), ('\u0645\u06cc', '\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645', False), ('a / casa; b, c', 'casa', True)]:
            self.assertEqual(bool(core.used_items([core.make_item(1, '', word, '')], text, W)), expected)
        self.assertTrue(core.used_items([core.make_item(1, '', 'abc', '')], 'xabcx', C))

    def test_settings_lifecycle(self):
        self.settings.update(writing_language=W)
        self.assertEqual(self.settings.load()['writing_language'], 'en')
        code = self.settings.add_language('  Svenska ', notes='note')
        self.assertEqual(self.settings.load()['custom_languages'][code]['name'], 'Svenska')
        self.settings.update(writing_language=code, exam='Swedex')
        self.settings.update(writing_language='en')
        self.settings.update(writing_language=code)
        self.assertEqual(self.settings.load()['exam'], 'Swedex')
        for name in ('svenska', 'FINNISH', 'ti\u1ebfng ph\u1ea7n lan', 'tie\u0302\u0301ng pha\u0302\u0300n lan',
                     'Español', 'Deutsch', '日本語', '西班牙语'):
            with self.assertRaises(ai.LanguageError) as e: self.settings.add_language(name)
            self.assertEqual(e.exception.kind, 'duplicate')
        for name in ('', '  '):
            with self.assertRaises(ai.LanguageError) as e: self.settings.add_language(name)
            self.assertEqual(e.exception.kind, 'empty')
        self.settings.edit_language(code, 'SVENSKA', 'new')
        other = self.settings.add_language('Other')
        self.assertEqual(ai.active_languages(self.settings.load()['custom_languages'])[-2:], [other, code])
        with self.assertRaises(ai.LanguageError): self.settings.edit_language(code, 'Other', '')
        self.settings.remove_language(code)
        self.assertEqual(self.settings.load()['writing_language'], 'en')
        self.assertTrue(self.settings.load()['custom_languages'][code]['removed'])
        self.assertEqual(self.settings.add_language('svenska', notes='new'), code)
        self.settings.remove_language(code)
        self.assertNotEqual(self.settings.add_language('svenska', True), code)
        self.settings.restore_language(code, 'Custom language')
        self.assertEqual(self.settings.load()['custom_languages'][code]['name'], 'svenska 2')
        self.settings.restore_language(W, 'Other')
        self.assertEqual(self.settings.load()['custom_languages'][W]['name'], 'Other 2')
        self.settings.restore_language('en', 'ignored')
        self.settings.restore_language('bad', 'ignored')
        self.assertNotIn('en', self.settings.load()['custom_languages'])

    def test_joiners_survive_cleaning(self):
        name = 'فارسی‌ها'
        code = self.settings.add_language(name, notes=name)
        record = self.settings.load()['custom_languages'][code]
        self.assertEqual((record['name'], record['notes']), (name, name))
        with self.assertRaises(ai.LanguageError) as e: self.settings.add_language('‌ ‍')
        self.assertEqual(e.exception.kind, 'empty')

    def test_clean_limit_and_corruption(self):
        code = self.settings.add_language(' a\n\tb ' + 'x'*50, notes='n\n' + 'x'*400)
        record = self.settings.load()['custom_languages'][code]
        self.assertEqual(len(record['name']), 40)
        self.assertTrue(record['name'].startswith('a b '))
        self.assertEqual(len(record['notes']), 300)
        self.assertNotIn('\n', record['notes'])
        for i in range(29): self.settings.add_language('Language '+str(i))
        with self.assertRaises(ai.LanguageError) as e: self.settings.add_language('Extra')
        self.assertEqual(e.exception.kind, 'limit')
        self.settings.remove_language(code)
        self.settings.add_language('Extra')
        with self.assertRaises(ai.LanguageError) as e: self.settings.add_language(record['name'])
        self.assertEqual(e.exception.kind, 'limit')
        self.settings.restore_language(code, 'Custom')
        self.assertFalse(self.settings.load()['custom_languages'][code]['removed'])
        for raw in ([], 'x', {'en': {}}, {W: 'no'}, {W: {'name': 5}}):
            core.write_json_atomic(self.path, {'custom_languages': raw})
            self.assertEqual(self.settings.load()['custom_languages'], {})
            self.settings.update(model='test')
        core.write_json_atomic(self.path, {'custom_languages': {W: {'name': 'Good', 'notes': 5, 'removed': 'yes'}, C: 'bad'}})
        self.assertEqual(self.settings.load()['custom_languages'], {W: {'name': 'Good', 'notes': '', 'removed': False}})
        self.settings.update(model='test')
        self.assertIn(W, self.settings.load()['custom_languages'])
        core.write_json_atomic(self.path, {})
        self.assertEqual(self.settings.load()['custom_languages'], {})
