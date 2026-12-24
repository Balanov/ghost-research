"""Java: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a class body wrapped in
WRAP (four lines), so a fixture line N is line N + 4 in the scanned source.
The compile test builds every fixture and every patched fixture as a real
class, so a patch that only looks right fails.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import java
from support import compiles_with_javac

WRAP = 'import java.util.*;\nimport java.util.List;\n\npublic class %s {\n'


def unit(body, cls='Sample'):
    return WRAP % cls + body + '}\n'


# name, class body, [(function, line in the wrapped source, family, sorted variants)], {variant: patched body}
CASES = [
    ('regex_compile', '''public boolean valid(String code) {
    return java.util.regex.Pattern.compile("^[A-Z]{3}$").matcher(code).matches();
}
''', [('valid', 6, 'regex', ['pattern_all'])], {'pattern_all': '''private static final java.util.regex.Pattern _ghost_rx_6_12 = java.util.regex.Pattern.compile("^[A-Z]{3}$");

public boolean valid(String code) {
    return _ghost_rx_6_12.matcher(code).matches();
}
'''}),
    ('string_matches', '''public boolean isCode(String s) {
    return s.matches("^[a-z]+$");
}
''', [('isCode', 6, 'regex', ['pattern_all'])], {'pattern_all': '''private static final java.util.regex.Pattern _ghost_rx_6_12 = java.util.regex.Pattern.compile("^[a-z]+$");

public boolean isCode(String s) {
    return _ghost_rx_6_12.matcher(s).matches();
}
'''}),
    ('replace_all', '''public String clean(String s) {
    return s.replaceAll("[^a-z]", "");
}
''', [('clean', 6, 'regex', ['pattern_all'])], {'pattern_all': '''private static final java.util.regex.Pattern _ghost_rx_6_12 = java.util.regex.Pattern.compile("[^a-z]");

public String clean(String s) {
    return _ghost_rx_6_12.matcher(s).replaceAll("");
}
'''}),
    ('split_limit', '''public String[] parts(String s) {
    return s.split("[,;]", 2);
}
''', [('parts', 6, 'regex', ['pattern_all'])], {'pattern_all': '''private static final java.util.regex.Pattern _ghost_rx_6_12 = java.util.regex.Pattern.compile("[,;]");

public String[] parts(String s) {
    return _ghost_rx_6_12.split(s, 2);
}
'''}),
    ('split_metachar', '''public String[] parts(String s) {
    return s.split("|", 2);
}
''', [('parts', 6, 'regex', ['pattern_all'])], {'pattern_all': '''private static final java.util.regex.Pattern _ghost_rx_6_12 = java.util.regex.Pattern.compile("|");

public String[] parts(String s) {
    return _ghost_rx_6_12.split(s, 2);
}
'''}),
    ('loop_lower', '''public String join(String prefix, List<String> items) {
    StringBuilder out = new StringBuilder();
    for (String item : items) {
        out.append(prefix.toLowerCase()).append(item);
    }
    return out.toString();
}
''', [('join', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''public String join(String prefix, List<String> items) {
    StringBuilder out = new StringBuilder();
    final String _ghost_invariant_7 = prefix.toLowerCase();
    for (String item : items) {
        out.append(_ghost_invariant_7).append(item);
    }
    return out.toString();
}
'''}),
    ('parse_int', '''public int count(String text, List<String> items) {
    int n = 0;
    for (String item : items) {
        if (item.length() > Integer.parseInt(text)) {
            n++;
        }
    }
    return n;
}
''', [('count', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''public int count(String text, List<String> items) {
    int n = 0;
    final int _ghost_invariant_7 = Integer.parseInt(text);
    for (String item : items) {
        if (item.length() > _ghost_invariant_7) {
            n++;
        }
    }
    return n;
}
'''}),
    ('lambda_in_loop', '''public void run(List<String> items, String prefix) {
    for (String item : items) {
        items.forEach(x -> System.out.println(prefix.toLowerCase() + x));
    }
}
''', [('run', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''public void run(List<String> items, String prefix) {
    final String _ghost_invariant_6 = prefix.toLowerCase();
    for (String item : items) {
        items.forEach(x -> System.out.println(_ghost_invariant_6 + x));
    }
}
'''}),
    ('neg_dynamic', '''public boolean valid(String code, String pattern) {
    return java.util.regex.Pattern.compile(pattern).matcher(code).matches();
}
''', [], {}),
    ('neg_interface_default', '''interface Shape {
    default boolean isCode(String s) {
        return s.matches("^[a-z]+$");
    }
}
''', [], {}),
    ('neg_split_plain_char', '''public String[] parts(String s) {
    return s.split(",");
}
''', [], {}),
    ('neg_matches_other_type', '''static class Checker {
    boolean matches(String pattern) {
        return false;
    }
}

public boolean isCode(Checker c) {
    return c.matches("x");
}
''', [], {}),
    ('neg_loop_var', '''public String join(List<String> prefixes) {
    StringBuilder out = new StringBuilder();
    for (String prefix : prefixes) {
        out.append(prefix.toLowerCase());
    }
    return out.toString();
}
''', [], {}),
    ('neg_assigned', '''public String join(String prefix, List<String> items) {
    StringBuilder out = new StringBuilder();
    for (String item : items) {
        out.append(prefix.toLowerCase());
        prefix = item;
    }
    return out.toString();
}
''', [], {}),
    ('neg_anonymous_class', '''public Runnable make() {
    return new Runnable() {
        public void run() {
            java.util.regex.Pattern.compile("x");
        }
    };
}
''', [], {}),
    ('neg_field', '''private final java.util.regex.Pattern p = java.util.regex.Pattern.compile("x");

public boolean valid(String code) {
    return p.matcher(code).matches();
}
''', [], {}),
    ('neg_length', '''public int total(String prefix, List<String> items) {
    int n = 0;
    for (String item : items) {
        n += item.length() + prefix.length();
    }
    return n;
}
''', [], {}),
]


class Java(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = java.discover(unit(src))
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
        result = compiles_with_javac(sources)
        if result is None:
            self.skipTest('no JDK in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_patched_fixture_compiles_without_the_regex_import(self):
        # A file that only calls String.matches usually has no import for java.util.regex.
        _, _, _, patched = next(c for c in CASES if c[0] == 'string_matches')
        body = patched['pattern_all']
        source = 'public class NoImport {\n' + body + '}\n'
        result = compiles_with_javac({'NoImport': source})
        if result is None:
            self.skipTest('no JDK in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('class A { void f() { String s = "open; } }\n', 'class A { void f() {\n',
                    'class A { void f() { } } }\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                java.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
