"""The home page may only show languages that exist, are tested and are described honestly."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'tests')]

from ghostscan.langs import LANGS
from languages import LANGUAGES


def load(path):
    spec = importlib.util.spec_from_file_location('checked_' + Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PageLanguages(unittest.TestCase):
    def test_every_language_on_the_page_has_a_pack_and_a_test(self):
        codes = [L['code'] for L in LANGUAGES]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(codes[0], 'python')
        for L in LANGUAGES:
            with self.subTest(L['code']):
                if L['code'] not in ('python', 'typescript'):
                    self.assertIn(L['code'], LANGS)
                    self.assertEqual(LANGS[L['code']].LANGUAGE, L['code'])
                self.assertTrue((ROOT / L['test']).is_file(), L['test'])

    def test_fixture_counts_match_the_test_files(self):
        for L in LANGUAGES:
            if 'cases' not in L:
                continue
            with self.subTest(L['code']):
                every = load(L['test']).CASES
                self.assertGreaterEqual(sum(1 for c in every if c[-2]), 6)
                self.assertGreaterEqual(sum(1 for c in every if not c[-2]), 6)
                cases = [c for c in every if c[1].endswith('.ts')] if L['code'] == 'typescript' else every
                self.assertEqual(L['cases'], len(cases))
                self.assertGreaterEqual(sum(1 for c in cases if c[-2]), 3)

    def test_colours_and_text_are_complete(self):
        for L in LANGUAGES:
            with self.subTest(L['code']):
                for key in ('light', 'night', 'dark'):
                    self.assertRegex(L[key], r'^#[0-9a-f]{6}$')
                self.assertTrue(L['name'])
                self.assertEqual(len(L['lede']), 2)
                if 'lines' in L:
                    self.assertEqual(len(L['lines']), 3)
                    for line in L['lines']:
                        self.assertEqual(len(line), 3)
                        self.assertTrue(line[2].strip())
                    for key in ('head', 'sig', 'heading', 'intro', 'key', 'check', 'tool'):
                        self.assertTrue(L[key])

    def test_no_speed_claims_for_languages_without_timings(self):
        banned = re.compile(r'\d+\s*%|быстрее|ускорит|ускорени|faster|speed-?up', re.I)
        for L in LANGUAGES:
            if 'lines' not in L:
                continue
            with self.subTest(L['code']):
                text = ' '.join([L['lede'][0], L['lede'][1], L['intro'][0], L['intro'][1],
                                 L['check'][0], L['check'][1]])
                self.assertIsNone(banned.search(text), text)

    def test_built_page_lists_the_same_languages(self):
        page = (ROOT / 'docs' / 'index.html').read_text('utf8')
        self.assertEqual(page.count('role="tab" '), len(LANGUAGES))
        self.assertEqual(page.count('role="tabpanel" '), len(LANGUAGES))
        for L in LANGUAGES:
            with self.subTest(L['code']):
                self.assertIn('id="tab-%s"' % L['code'], page)
                self.assertIn('id="panel-%s"' % L['code'], page)
                self.assertIn('data-for="%s"' % L['code'], page)
        self.assertIn('Замеров скорости нет', page)
        self.assertIn('No timings', page)


if __name__ == '__main__':
    unittest.main(verbosity=2)
