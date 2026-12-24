"""C++: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture body is wrapped in HEADER
(eight lines), so a fixture line N is line N + 8 in the scanned source.
The compile test builds every fixture and every patched fixture as a real C++
translation unit with one g++ invocation; negative fixtures compile too.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import cpp

HEADER = ('#include <algorithm>\n'
          '#include <cmath>\n'
          '#include <cstdio>\n'
          '#include <cstdlib>\n'
          '#include <regex>\n'
          '#include <string>\n'
          '#include <vector>\n'
          '\n')


def unit(body):
    return HEADER + body


def _toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent.parent / '.toolchains'))


def _gxx():
    exe = _toolchains() / 'mingw' / 'mingw64' / 'bin' / 'g++.exe'
    return exe if exe.is_file() else None


def compiles_with_gxx(sources):
    exe = _gxx()
    if exe is None:
        return None
    home = _toolchains() / 'home'
    home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['PATH'] = str(exe.parent) + os.pathsep + env.get('PATH', '')
    env['TMP'] = env['TEMP'] = str(home)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        names = []
        for k, text in enumerate(sources):
            (base / ('F%d.cpp' % k)).write_text(text, encoding='utf8', newline='')
            names.append('F%d.cpp' % k)
        try:
            r = subprocess.run([str(exe), '-std=c++20', '-fsyntax-only', '-Wall', '-Wextra', *names],
                               cwd=str(base), env=env, capture_output=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('inv_stoi', '''int total(const std::string& text, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::stoi(text);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(const std::string& text, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = std::stoi(text);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_stol', '''long total(const std::string& text, int limit) {
    long s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::stol(text);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''long total(const std::string& text, int limit) {
    long s = 0;
    const auto _ghost_invariant_11 = std::stol(text);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_stod', '''double total(const std::string& text, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::stod(text);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(const std::string& text, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::stod(text);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_abs', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(int n, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = std::abs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_fabs', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::fabs(x);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::fabs(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_sqrt', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::sqrt(x);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::sqrt(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_floor', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::floor(x);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::floor(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_ceil', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::ceil(x);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::ceil(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_round', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::round(x);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::round(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_pow', '''double total(double x, double y, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::pow(x, y);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(double x, double y, int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::pow(x, y);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_min', '''int total(int a, int b, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::min(a, b);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(int a, int b, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = std::min(a, b);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_max', '''int total(int a, int b, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::max(a, b);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(int a, int b, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = std::max(a, b);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('inv_size', '''int total(const std::string& text, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += static_cast<int>(text.size());
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(const std::string& text, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = text.size();
    for (int i = 0; i < limit; i++) {
        s += static_cast<int>(_ghost_invariant_11);
    }
    return s;
}
''',
    }),
    ('inv_length', '''int total(const std::string& text, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += static_cast<int>(text.length());
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''int total(const std::string& text, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = text.length();
    for (int i = 0; i < limit; i++) {
        s += static_cast<int>(_ghost_invariant_11);
    }
    return s;
}
''',
    }),
    ('inv_literal_arg', '''double total(int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += std::sqrt(2.0);
    }
    return s;
}
''', [('total', 11, 'invariant', ['invariant_11'])], {
        'invariant_11': '''double total(int limit) {
    double s = 0.0;
    const auto _ghost_invariant_11 = std::sqrt(2.0);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''',
    }),
    ('rx_basic', '''int check(const std::string& s) {
    std::regex re("^[a-z]+$");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [('check', 10, 'regex', ['static_const_10'])], {
        'static_const_10': '''int check(const std::string& s) {
    static const std::regex re("^[a-z]+$");
    return std::regex_search(s, re) ? 1 : 0;
}
''',
    }),
    ('rx_raw_literal', '''int check(const std::string& s) {
    std::regex pat(R"([a-z]+)");
    return std::regex_search(s, pat) ? 1 : 0;
}
''', [('check', 10, 'regex', ['static_const_10'])], {
        'static_const_10': '''int check(const std::string& s) {
    static const std::regex pat(R"([a-z]+)");
    return std::regex_search(s, pat) ? 1 : 0;
}
''',
    }),
    ('rx_prefixed_strings_around', '''int check(const std::string& s) {
    const wchar_t* label = L"pat";
    const char8_t* tag = u8"x";
    (void)label;
    (void)tag;
    std::regex re("[0-9]+");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [('check', 14, 'regex', ['static_const_14'])], {
        'static_const_14': '''int check(const std::string& s) {
    const wchar_t* label = L"pat";
    const char8_t* tag = u8"x";
    (void)label;
    (void)tag;
    static const std::regex re("[0-9]+");
    return std::regex_search(s, re) ? 1 : 0;
}
''',
    }),
    ('rx_member_function', '''struct Matcher {
    int run(const std::string& s) {
        std::regex re("[0-9]+");
        return std::regex_search(s, re) ? 1 : 0;
    }
};
''', [('run', 11, 'regex', ['static_const_11'])], {
        'static_const_11': '''struct Matcher {
    int run(const std::string& s) {
        static const std::regex re("[0-9]+");
        return std::regex_search(s, re) ? 1 : 0;
    }
};
''',
    }),
    ('rx_after_statement', '''int check(const std::string& s) {
    int n = 0;
    std::regex re("a+");
    n += std::regex_search(s, re) ? 1 : 0;
    return n;
}
''', [('check', 11, 'regex', ['static_const_11'])], {
        'static_const_11': '''int check(const std::string& s) {
    int n = 0;
    static const std::regex re("a+");
    n += std::regex_search(s, re) ? 1 : 0;
    return n;
}
''',
    }),
    ('rx_comment_like_pattern', '''int check(const std::string& s) {
    std::regex re("https?://[a-z]+");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [('check', 10, 'regex', ['static_const_10'])], {
        'static_const_10': '''int check(const std::string& s) {
    static const std::regex re("https?://[a-z]+");
    return std::regex_search(s, re) ? 1 : 0;
}
''',
    }),
    ('neg_digit_separators', '''int total(int n) {
    int s = 0;
    for (int i = 0; i < 1'000'000; i++) {
        s += i;
    }
    return s + n;
}
''', [], {}),
    ('neg_dynamic_arg', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n + 1);
    }
    return s;
}
''', [], {}),
    ('neg_written', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n);
        n = i;
    }
    return s;
}
''', [], {}),
    ('neg_written_after_loop', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n);
    }
    n++;
    return s;
}
''', [], {}),
    ('neg_loop_var', '''int total(int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(i);
    }
    return s;
}
''', [], {}),
    ('neg_passed_to_call', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n);
        std::printf("%d", n);
    }
    return s;
}
''', [], {}),
    ('neg_mutated_by_method_call', '''int total(std::vector<int>& items, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        items.push_back(i);
        s += static_cast<int>(items.size());
    }
    return s;
}
''', [], {}),
    ('neg_receiver_chain', '''struct Box {
    std::vector<int> items;
};

int total(const Box& box, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += static_cast<int>(box.items.size());
    }
    return s;
}
''', [], {}),
    ('neg_own_qualifier', '''int total(int n, int limit) {
    struct std {
        static int abs(int x) { return x; }
    };
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += std::abs(n);
    }
    return s;
}
''', [], {}),
    ('neg_regex_nested_block', '''int check(const std::string& s, bool flag) {
    int r = 0;
    if (flag) {
        std::regex re("a+");
        r = std::regex_search(s, re) ? 1 : 0;
    }
    return r;
}
''', [], {}),
    ('neg_regex_lambda', '''int check(const std::string& s) {
    auto run = [&]() {
        std::regex re("a+");
        return std::regex_search(s, re) ? 1 : 0;
    };
    return run();
}
''', [], {}),
    ('neg_regex_written', '''int check(const std::string& s) {
    std::regex re("a+");
    if (s.empty()) {
        re = std::regex("b+");
    }
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_address', '''int check(const std::string& s) {
    std::regex re("a+");
    const std::regex* p = &re;
    return std::regex_search(s, *p) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_receiver', '''int check(const std::string& s) {
    std::regex re("a+");
    int n = static_cast<int>(re.mark_count());
    return n + (std::regex_search(s, re) ? 1 : 0);
}
''', [], {}),
    ('neg_regex_dynamic', '''int check(const std::string& s, const std::string& pattern) {
    std::regex re(pattern);
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_two_args', '''int check(const std::string& s) {
    std::regex re("a+", std::regex::icase);
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_assign_form', '''int check(const std::string& s) {
    std::regex re = std::regex("a+");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_brace_init', '''int check(const std::string& s) {
    std::regex re{"a+"};
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_global', '''std::regex re("a+");

int check(const std::string& s) {
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_already_static', '''int check(const std::string& s) {
    static const std::regex re("a+");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_concat_literals', '''int check(const std::string& s) {
    std::regex re("a" "b");
    return std::regex_search(s, re) ? 1 : 0;
}
''', [], {}),
    ('neg_regex_inline_if', '''int check(const std::string& s, bool flag) {
    if (flag)
        std::regex re("a+");
    return s.empty() && flag ? 1 : 0;
}
''', [], {}),
    ('neg_empty_loop', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
    }
    return s + n;
}
''', [], {}),
    ('neg_no_loop', '''int total(int n) {
    return std::abs(n);
}
''', [], {}),
    ('neg_already_hoisted', '''int total(int n, int limit) {
    int s = 0;
    const auto _ghost_invariant_11 = std::abs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_11;
    }
    return s;
}
''', [], {}),
    ('neg_macro_body_braces', '''#define WITH_LOOP(x, limit) do { \\
    int q = 0; \\
    for (int i = 0; i < (limit); i++) { \\
        q += std::abs(x); \\
    } \\
} while (0)

int unused(int n) {
    return std::abs(n);
}
''', [], {}),
]


class Cpp(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, body, want, patched in CASES:
            with self.subTest(name):
                sites = cpp.discover(unit(body))
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], unit(text))

    def test_original_and_patched_fixtures_compile(self):
        sources = []
        for name, body, _, patched in CASES:
            sources.append(unit(body))
            for text in patched.values():
                sources.append(unit(text))
        result = compiles_with_gxx(sources)
        if result is None:
            self.skipTest('no MinGW g++ in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_patched_sources_report_nothing_again(self):
        for name, body, _, patched in CASES:
            for variant, text in patched.items():
                with self.subTest(name=name, variant=variant):
                    self.assertEqual(cpp.discover(unit(text)), [])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('int f() {\n    const char* s = "open;\n}\n',
                    '/* open\nint f() {}\n',
                    'const char* s = R"(open);\n',
                    '#define X /* open\n',
                    'int f() {\n',
                    'int f() { } }\n',
                    'int f(int x {\n    return x;\n}\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                cpp.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
