"""C#: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a class body wrapped in
WRAP (six lines), so a fixture line N is line N + 6 in the scanned source.
The compile test builds every fixture and every patched fixture as a real
class, so a patch that only looks right fails.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import csharp
from support import compiles_with_dotnet

WRAP = ('using System;\nusing System.Collections.Generic;\nusing System.Text;\n'
        'using System.Text.RegularExpressions;\n\npublic class %s {\n')


def unit(body, cls='Sample'):
    return WRAP % cls + body + '}\n'


CASES = [
    ('regex_new', '''public bool Valid(string code)
{
    return new Regex("^[A-Z]{3}$").IsMatch(code);
}
''', [('Valid', 9, 'regex', ['pattern_all'])], {'pattern_all': '''private static readonly System.Text.RegularExpressions.Regex _ghost_rx_9_12 = new System.Text.RegularExpressions.Regex("^[A-Z]{3}$");

public bool Valid(string code)
{
    return _ghost_rx_9_12.IsMatch(code);
}
'''}),
    ('regex_static', '''public bool Valid(string code)
{
    return Regex.IsMatch(code, "^[a-z]+$");
}
''', [('Valid', 9, 'regex', ['pattern_all'])], {'pattern_all': '''private static readonly System.Text.RegularExpressions.Regex _ghost_rx_9_12 = new System.Text.RegularExpressions.Regex("^[a-z]+$");

public bool Valid(string code)
{
    return _ghost_rx_9_12.IsMatch(code);
}
'''}),
    ('regex_replace', '''public string Clean(string s)
{
    return Regex.Replace(s, "[^a-z]", "");
}
''', [('Clean', 9, 'regex', ['pattern_all'])], {'pattern_all': '''private static readonly System.Text.RegularExpressions.Regex _ghost_rx_9_12 = new System.Text.RegularExpressions.Regex("[^a-z]");

public string Clean(string s)
{
    return _ghost_rx_9_12.Replace(s, "");
}
'''}),
    ('loop_lower', '''public string Join(string prefix, List<string> items)
{
    var outp = new StringBuilder();
    foreach (var item in items)
    {
        outp.Append(prefix.ToLower());
        outp.Append(item);
    }
    return outp.ToString();
}
''', [('Join', 10, 'invariant', ['invariant_10'])], {'invariant_10': '''public string Join(string prefix, List<string> items)
{
    var outp = new StringBuilder();
    var _ghost_invariant_10 = prefix.ToLower();
    foreach (var item in items)
    {
        outp.Append(_ghost_invariant_10);
        outp.Append(item);
    }
    return outp.ToString();
}
'''}),
    ('parse_int', '''public int Count(string text, List<string> items)
{
    var n = 0;
    for (var i = 0; i < items.Count; i++)
    {
        if (items[i].Length > int.Parse(text))
        {
            n++;
        }
    }
    return n;
}
''', [('Count', 10, 'invariant', ['invariant_10'])], {'invariant_10': '''public int Count(string text, List<string> items)
{
    var n = 0;
    var _ghost_invariant_10 = int.Parse(text);
    for (var i = 0; i < items.Count; i++)
    {
        if (items[i].Length > _ghost_invariant_10)
        {
            n++;
        }
    }
    return n;
}
'''}),
    ('lambda_in_loop', '''public void Run(List<string> items, string prefix)
{
    foreach (var item in items)
    {
        items.ForEach(x => Console.WriteLine(prefix.ToLower() + x));
    }
}
''', [('Run', 9, 'invariant', ['invariant_9'])], {'invariant_9': '''public void Run(List<string> items, string prefix)
{
    var _ghost_invariant_9 = prefix.ToLower();
    foreach (var item in items)
    {
        items.ForEach(x => Console.WriteLine(_ghost_invariant_9 + x));
    }
}
'''}),
    ('nbsp_whitespace', '''public bool Valid(string code)
{
    return\u00a0new Regex("^[a-z]+$").IsMatch(code);
}
''', [('Valid', 9, 'regex', ['pattern_all'])], {'pattern_all': '''private static readonly System.Text.RegularExpressions.Regex _ghost_rx_9_12 = new System.Text.RegularExpressions.Regex("^[a-z]+$");

public bool Valid(string code)
{
    return\u00a0_ghost_rx_9_12.IsMatch(code);
}
'''}),
    ('neg_dynamic', '''public bool Valid(string code, string pattern)
{
    return new Regex(pattern).IsMatch(code);
}
''', [], {}),
    ('neg_loop_var', '''public string Join(List<string> prefixes)
{
    var outp = new StringBuilder();
    foreach (var prefix in prefixes)
    {
        outp.Append(prefix.ToLower());
    }
    return outp.ToString();
}
''', [], {}),
    ('neg_assigned', '''public string Join(string prefix, List<string> items)
{
    var outp = new StringBuilder();
    foreach (var item in items)
    {
        outp.Append(prefix.ToLower());
        prefix = item;
    }
    return outp.ToString();
}
''', [], {}),
    ('neg_local_function', '''public bool Check(string code)
{
    bool Inner(string s)
    {
        return new Regex("x").IsMatch(s);
    }
    return Inner(code);
}
''', [], {}),
    ('neg_property', '''public bool Valid => new Regex("x").IsMatch("x");
''', [], {}),
    ('neg_interface_method', '''interface IShape
{
    bool IsCode(string s)
    {
        return Regex.IsMatch(s, "^[a-z]+$");
    }
}
''', [], {}),
    ('neg_field', '''private static readonly Regex r = new System.Text.RegularExpressions.Regex("x");

public bool Valid(string code)
{
    return r.IsMatch(code);
}
''', [], {}),
]


class CSharp(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = csharp.discover(unit(src))
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], unit(text))

    def test_original_and_patched_fixtures_compile(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['F%d' % k] = unit(src, 'F%d' % k)
            for variant, text in patched.items():
                cls = 'F%d%s' % (k, variant.replace('_', ''))
                sources[cls] = unit(text, cls)
        result = compiles_with_dotnet(sources)
        if result is None:
            self.skipTest('no .NET SDK in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_patched_fixture_compiles_without_the_regex_import(self):
        # A file that only calls Regex.IsMatch usually has no using for the namespace.
        _, _, _, patched = next(c for c in CASES if c[0] == 'regex_static')
        head = ('using System;\nusing System.Collections.Generic;\nusing System.Text;\nusing System.Linq;\n\n'
                'public class NoImport {\n')
        result = compiles_with_dotnet({'NoImport': head + patched['pattern_all'] + '}\n'})
        if result is None:
            self.skipTest('no .NET SDK in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('class A { void F() { var s = "open; } }\n', 'class A { void F() {\n',
                    'class A { void F() { } } }\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                csharp.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
