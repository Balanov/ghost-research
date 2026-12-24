"""C: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture body is wrapped in HEADER
(six lines), so a fixture line N is line N + 6 in the scanned source.
The compile test builds every fixture and every patched fixture as a real C
translation unit with one gcc invocation; negative fixtures compile too.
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
from ghostscan.langs import c

HEADER = ('#include <ctype.h>\n'
          '#include <math.h>\n'
          '#include <stdio.h>\n'
          '#include <stdlib.h>\n'
          '#include <string.h>\n'
          '\n')


def unit(body):
    return HEADER + body


def _toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent.parent / '.toolchains'))


def _gcc():
    exe = _toolchains() / 'mingw' / 'mingw64' / 'bin' / 'gcc.exe'
    return exe if exe.is_file() else None


def compiles_with_gcc(sources):
    exe = _gcc()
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
            (base / ('F%d.c' % k)).write_text(text, encoding='utf8', newline='')
            names.append('F%d.c' % k)
        try:
            r = subprocess.run([str(exe), '-std=c11', '-fsyntax-only', '-Wall', '-Wextra', *names],
                               cwd=str(base), env=env, capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('inv_abs', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int n, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = abs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_toupper', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += toupper(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = toupper(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_tolower', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += tolower(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = tolower(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isdigit', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isdigit(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isdigit(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isalpha', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isalpha(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isalpha(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isalnum', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isalnum(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isalnum(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isspace', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isspace(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isspace(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isupper', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isupper(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isupper(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_islower', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += islower(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = islower(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_isxdigit', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += isxdigit(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = isxdigit(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_ispunct', '''int total(int c, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += ispunct(c);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int c, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = ispunct(c);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_labs', '''long total(long n, int limit) {
    long s = 0;
    for (int i = 0; i < limit; i++) {
        s += labs(n);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''long total(long n, int limit) {
    long s = 0;
    const long _ghost_invariant_9 = labs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_llabs', '''long long total(long long n, int limit) {
    long long s = 0;
    for (int i = 0; i < limit; i++) {
        s += llabs(n);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''long long total(long long n, int limit) {
    long long s = 0;
    const long long _ghost_invariant_9 = llabs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_fabs', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += fabs(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = fabs(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_sqrt', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += sqrt(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = sqrt(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_floor', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += floor(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = floor(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_ceil', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += ceil(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = ceil(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_round', '''double total(double x, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += round(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = round(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_pow', '''double total(double x, double y, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += pow(x, y);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, double y, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = pow(x, y);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_fmin', '''double total(double x, double y, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += fmin(x, y);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, double y, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = fmin(x, y);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_fmax', '''double total(double x, double y, int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += fmax(x, y);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(double x, double y, int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = fmax(x, y);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_fabsf', '''float total(float x, int limit) {
    float s = 0.0f;
    for (int i = 0; i < limit; i++) {
        s += fabsf(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''float total(float x, int limit) {
    float s = 0.0f;
    const float _ghost_invariant_9 = fabsf(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_sqrtf', '''float total(float x, int limit) {
    float s = 0.0f;
    for (int i = 0; i < limit; i++) {
        s += sqrtf(x);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''float total(float x, int limit) {
    float s = 0.0f;
    const float _ghost_invariant_9 = sqrtf(x);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_literal_arg', '''double total(int limit) {
    double s = 0.0;
    for (int i = 0; i < limit; i++) {
        s += sqrt(2.0);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''double total(int limit) {
    double s = 0.0;
    const double _ghost_invariant_9 = sqrt(2.0);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''',
    }),
    ('inv_binary_amp', '''int total(int a, int mask, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(a) + (mask & a);
    }
    return s;
}
''', [('total', 9, 'invariant', ['invariant_9'])], {
        'invariant_9': '''int total(int a, int mask, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = abs(a);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9 + (mask & a);
    }
    return s;
}
''',
    }),
    ('inv_while', '''int total(int n, int limit) {
    int s = 0;
    int i = 0;
    while (i < limit) {
        s += abs(n);
        i++;
    }
    return s;
}
''', [('total', 10, 'invariant', ['invariant_10'])], {
        'invariant_10': '''int total(int n, int limit) {
    int s = 0;
    int i = 0;
    const int _ghost_invariant_10 = abs(n);
    while (i < limit) {
        s += _ghost_invariant_10;
        i++;
    }
    return s;
}
''',
    }),
    ('inv_do', '''int total(int n, int limit) {
    int s = 0;
    int i = 0;
    do {
        s += abs(n);
        i++;
    } while (i < limit);
    return s;
}
''', [('total', 10, 'invariant', ['invariant_10'])], {
        'invariant_10': '''int total(int n, int limit) {
    int s = 0;
    int i = 0;
    const int _ghost_invariant_10 = abs(n);
    do {
        s += _ghost_invariant_10;
        i++;
    } while (i < limit);
    return s;
}
''',
    }),
    ('neg_dynamic_arg', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n + 1);
    }
    return s;
}
''', [], {}),
    ('neg_written', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
        n = i;
    }
    return s;
}
''', [], {}),
    ('neg_written_after_loop', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    n++;
    return s;
}
''', [], {}),
    ('neg_loop_var', '''int total(int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(i);
    }
    return s;
}
''', [], {}),
    ('neg_passed_to_call', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
        printf("%d", n);
    }
    return s;
}
''', [], {}),
    ('neg_own_definition', '''int abs(int x) {
    return x < 0 ? -x : x;
}

int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    return s;
}
''', [], {}),
    ('neg_macro_define', '''#define abs(x) ((x) < 0 ? -(x) : (x))

int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    return s;
}
''', [], {}),
    ('neg_macro_body_braces', '''#define WITH_LOOP(x, limit) do { \\
    int q = 0; \\
    for (int i = 0; i < (limit); i++) { \\
        q += abs(x); \\
    } \\
} while (0)

int unused(int n) {
    return abs(n);
}
''', [], {}),
    ('neg_pointer_function', '''int total(const char *text, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        s += (int)strlen(text);
    }
    return s;
}
''', [], {}),
    ('neg_address_of', '''int total(int n, int limit) {
    int s = 0;
    int *p = &n;
    (void)p;
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    return s;
}
''', [], {}),
    ('neg_double_decl', '''int total(int n, int limit) {
    int s = 0;
    {
        int n = 5;
        s += n;
    }
    for (int i = 0; i < limit; i++) {
        s += abs(n);
    }
    return s;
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
    int s = abs(n);
    return s;
}
''', [], {}),
    ('neg_already_hoisted', '''int total(int n, int limit) {
    int s = 0;
    const int _ghost_invariant_9 = abs(n);
    for (int i = 0; i < limit; i++) {
        s += _ghost_invariant_9;
    }
    return s;
}
''', [], {}),
    ('neg_call_in_string_and_comment', '''int total(int n, int limit) {
    int s = 0;
    for (int i = 0; i < limit; i++) {
        puts("abs(n)");
        /* abs(n) */
    }
    return s + n;
}
''', [], {}),
]


class C(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, body, want, patched in CASES:
            with self.subTest(name):
                sites = c.discover(unit(body))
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
        result = compiles_with_gcc(sources)
        if result is None:
            self.skipTest('no MinGW gcc in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_patched_sources_report_nothing_again(self):
        for name, body, _, patched in CASES:
            for variant, text in patched.items():
                with self.subTest(name=name, variant=variant):
                    self.assertEqual(c.discover(unit(text)), [])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('int f(void) {\n    char *s = "open;\n}\n',
                    '/* open\nint f(void) {}\n',
                    '#define X /* open\n',
                    'int f(void) {\n',
                    'int f(void) { } }\n',
                    'int f(int x {\n    return x;\n}\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                c.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
