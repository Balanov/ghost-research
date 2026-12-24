"""Lexer, structure and report scaffolding shared by the language packs."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'studies/GHOST-02'))

from ghostscan.core import (LexError, Lexer, Spec, StructureError, Tokens, apply_edits, eol_of,
                            insert_offset, patch, statement_end, statement_start,
                            toplevel_statement_start)
from ghostscan.langs import go, javascript as js
from ghostscan.scan import scan_language


class Shared(unittest.TestCase):
    def test_patch_has_the_published_engine_format(self):
        from ghostlab import miner
        old, new = 'a\nb\nc\n', 'a\nB\nc\n'
        self.assertEqual(patch('src/x.py', old, new), miner.patch('src/x.py', old, new))

    def test_patch_keeps_crlf_lines(self):
        old, new = 'a\r\nb\r\nc\r\n', 'a\r\nB\r\nc\r\n'
        self.assertEqual(patch('x.js', old, new),
                         '--- a/x.js\n+++ b/x.js\n@@ -1,3 +1,3 @@\n a\r\n-b\r\n+B\r\n c\r\n')

    def test_apply_edits_replaces_ranges_without_shifting_offsets(self):
        self.assertEqual(apply_edits('0123456789', [(8, 9, 'X'), (1, 3, 'YY')]), '0YY34567X9')

    def test_eol_of_detects_the_dominant_line_ending(self):
        self.assertEqual(eol_of('a\nb\n'), '\n')
        self.assertEqual(eol_of('a\r\nb\r\nc\n'), '\r\n')
        self.assertEqual(eol_of('a\nb\r\nc\n'), '\n')

    def test_tokens_pair_brackets(self):
        src = 'f(a[0], {b: 1});'
        tk = Tokens(src, Lexer(js.SPEC).lex(src))
        self.assertEqual([tk.closer(1), tk.closer(3), tk.closer(7)], [12, 5, 11])
        self.assertEqual(tk.opener(12), 1)

    def test_tokens_reject_unbalanced_input(self):
        for src in ('f(a', 'f(a))', 'f(a]', '{'):
            with self.subTest(src=src), self.assertRaises(StructureError):
                Tokens(src, Lexer(js.SPEC).lex(src))

    def test_toplevel_statement_start_ignores_nested_blocks(self):
        src = 'const a = 1; function f() { g(); } h();\n'
        tk = Tokens(src, Lexer(js.SPEC).lex(src))
        sig = tk.sig
        inside = next(i for i, t in enumerate(sig) if t.kind == 'name' and t.text == 'g')
        self.assertEqual(sig[toplevel_statement_start(tk, inside)].text, 'function')
        self.assertEqual(sig[toplevel_statement_start(tk, len(sig) - 2)].text, 'h')

    def test_insert_offset_goes_before_attached_comments_only(self):
        src = '// header\n\n/** doc */\nfunction f() {}\n'
        tk = Tokens(src, Lexer(js.SPEC).lex(src))
        start = next(i for i, t in enumerate(tk.sig) if t.kind == 'name' and t.text == 'function')
        self.assertEqual(insert_offset(tk, start), src.index('/** doc */'))

    def test_insert_offset_stays_after_a_shebang(self):
        src = '#!/usr/bin/env node\nfunction f() {}\n'
        tk = Tokens(src, Lexer(js.SPEC).lex(src))
        self.assertEqual(insert_offset(tk, 0, shebang=True), src.index('function'))

    def test_statement_start_and_end_within_a_block(self):
        src = 'function f() { const a = 1; if (a) { g(a, b); } }\n'
        tk = Tokens(src, Lexer(js.SPEC).lex(src))
        sig = tk.sig
        g = next(i for i, t in enumerate(sig) if t.kind == 'name' and t.text == 'g')
        s = statement_start(tk, g)
        self.assertEqual(sig[s].text, 'g')
        self.assertEqual(sig[statement_end(tk, s)].text, '}')


class JavaScriptLexer(unittest.TestCase):
    def test_separates_comments_strings_regex_and_division(self):
        src = 'const a = 1 / 2; // not a regex\nconst r = /a\\/b[/]c/gi;\nconst s = "x // y /* z";\n'
        got = [(t.kind, t.text) for t in Lexer(js.SPEC).lex(src) if t.kind not in ('ws', 'comment')]
        self.assertEqual(got, [
            ('name', 'const'), ('name', 'a'), ('punct', '='), ('number', '1'), ('punct', '/'),
            ('number', '2'), ('punct', ';'),
            ('name', 'const'), ('name', 'r'), ('punct', '='), ('regex', '/a\\/b[/]c/gi'), ('punct', ';'),
            ('name', 'const'), ('name', 's'), ('punct', '='), ('string', '"x // y /* z"'), ('punct', ';')])

    def test_keeps_template_interpolation_as_code(self):
        src = 'const t = `a${x + `b${y}`}c`;\n'
        got = [(t.kind, t.text) for t in Lexer(js.SPEC).lex(src) if t.kind not in ('ws', 'comment')]
        self.assertEqual(got, [
            ('name', 'const'), ('name', 't'), ('punct', '='), ('punct', '`'), ('string', 'a'),
            ('punct', '${'), ('name', 'x'), ('punct', '+'), ('punct', '`'), ('string', 'b'),
            ('punct', '${'), ('name', 'y'), ('punct', '}'), ('punct', '`'), ('punct', '}'),
            ('string', 'c'), ('punct', '`'), ('punct', ';')])

    def test_reports_unterminated_literals(self):
        for src in ('const s = "abc;\n', 'const t = `abc;\n', '/* open\n', "const s = 'a\n"):
            with self.subTest(src=src), self.assertRaises(LexError):
                Lexer(js.SPEC).lex(src)

    def test_accepts_shebang_and_unicode_names(self):
        toks = [t for t in Lexer(js.SPEC).lex('#!/usr/bin/env node\nlet имя = 1;\n') if t.kind != 'ws']
        self.assertEqual([(t.kind, t.text) for t in toks],
                         [('comment', '#!/usr/bin/env node'), ('name', 'let'), ('name', 'имя'),
                          ('punct', '='), ('number', '1'), ('punct', ';')])

    def test_regex_may_follow_a_control_header(self):
        src = 'if (ok) /x/.test(s);\n'
        kinds = [t.kind for t in Lexer(js.SPEC).lex(src) if t.kind not in ('ws', 'comment')]
        self.assertIn('regex', kinds)


class Literals(unittest.TestCase):
    def test_specials_take_precedence_and_unsupported_literals_stop_the_scan(self):
        spec = Spec(line_comments=('//',),
                    specials=(lambda src, i: (src.index(')', i) + 1, 'string') if src.startswith('R(', i) else None,),
                    unsupported=(lambda src, i: src.startswith('"""', i),))
        got = [(t.kind, t.text) for t in Lexer(spec).lex('let a = R(raw); let b = "x";\n') if t.kind != 'ws']
        self.assertEqual(got, [('name', 'let'), ('name', 'a'), ('punct', '='), ('string', 'R(raw)'),
                               ('punct', ';'), ('name', 'let'), ('name', 'b'), ('punct', '='),
                               ('string', '"x"'), ('punct', ';')])
        with self.assertRaises(LexError):
            Lexer(spec).lex('let c = """open;\n')


class GoLexer(unittest.TestCase):
    def test_reads_raw_strings_runes_and_comments(self):
        src = 'package p\nvar s = `raw "quoted" // x`\nvar r = \'\\n\'\n// it\'s fine\n'
        got = [(t.kind, t.text) for t in Lexer(go.SPEC).lex(src) if t.kind not in ('ws', 'comment')]
        self.assertEqual(got, [
            ('name', 'package'), ('name', 'p'),
            ('name', 'var'), ('name', 's'), ('punct', '='), ('string', '`raw "quoted" // x`'),
            ('name', 'var'), ('name', 'r'), ('punct', '='), ('char', "'\\n'")])

    def test_rejects_an_unterminated_rune(self):
        with self.assertRaises(LexError):
            Lexer(go.SPEC).lex("package p\nvar r = 'a\n")


class Report(unittest.TestCase):
    GOOD = (b'function f(p, xs) {\n  for (const x of xs) {\n    console.log(p.toLowerCase(), x);\n  }\n}\n')
    BAD = b'const s = "open;\n'

    def test_report_has_the_published_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'report'
            stats, records = scan_language(js, [('a.js', self.GOOD), ('bad.js', self.BAD)], out, 12)
            self.assertEqual(stats, dict(project='local', files=2, parsed=1, parse_errors=1,
                                         sites=1, variants=1, previews=1))
            self.assertEqual(json.loads((out / 'errors.json').read_text('utf8')), [['bad.js', 'LexError']])
            row = json.loads((out / 'sites.json').read_text('utf8'))[0]
            self.assertEqual({k: row[k] for k in ('project', 'id', 'path', 'function', 'line', 'family',
                                                  'status', 'language', 'variants')},
                             dict(project='local', id='site-00001', path='a.js', function='f', line=2,
                                  family='invariant', status='needs_workload', language='javascript',
                                  variants=['invariant_2']))
            self.assertEqual(row['sha256'], __import__('hashlib').sha256(self.GOOD).hexdigest())
            preview = out / row['unverified_preview']
            self.assertEqual(preview.name, 'site-00001-invariant_2.unverified.diff')
            self.assertEqual(preview.read_text('utf8'), patch('a.js', self.GOOD.decode(), js.discover(self.GOOD.decode())[0].variants['invariant_2']))
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             sorted(['sites.json', 'summary.json', 'errors.json', preview.name]))

    def test_walk_yields_only_supported_sources_outside_ignored_folders(self):
        from ghostscan.walk import units
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('a.js', 'b.py', 'c.txt', 'node_modules/d.js', '.hidden/e.js', 'vendor/f.go'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'x')
            self.assertEqual([(code, rel) for code, rel, _ in units(root, {'javascript', 'go'})],
                             [('javascript', 'a.js')])

    def test_limit_caps_previews_not_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats, records = scan_language(js, [('a.js', self.GOOD)], Path(tmp) / 'r', 0)
            self.assertEqual((stats['sites'], stats['previews']), (1, 0))
            self.assertNotIn('unverified_preview', records[0])

    def test_a_defect_in_a_pack_is_reported_and_does_not_end_the_scan(self):
        class Broken:
            LANGUAGE = 'broken'

            def discover(self, src, path=''):
                if path == 'bad.js':
                    raise TypeError('boom')
                return js.discover(src, path)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'report'
            stats, records = scan_language(Broken(), [('bad.js', self.GOOD), ('a.js', self.GOOD)], out, 12)
            self.assertEqual((stats['files'], stats['parsed'], stats['parse_errors'], stats['sites']), (2, 1, 1, 1))
            self.assertEqual(json.loads((out / 'errors.json').read_text('utf8')),
                             [['bad.js', 'InternalError:TypeError']])

    def test_existing_output_directory_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'r'
            out.mkdir()
            with self.assertRaises(FileExistsError):
                scan_language(js, [('a.js', self.GOOD)], out, 12)


if __name__ == '__main__':
    unittest.main(verbosity=2)
