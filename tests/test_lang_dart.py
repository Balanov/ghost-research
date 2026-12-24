"""Dart: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a complete Dart source
file scanned as written, so a fixture line N is line N of the scanned source.
The compile test analyses every fixture and every patched fixture as real Dart
in ONE dart analyze invocation, so a patch that only looks right fails.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import dart
from support import toolchains


def dart_analyzes(sources):
    """sources: {file base name: Dart source}. None when the compiler is missing."""
    exes = sorted(toolchains().glob('dart*/dart-sdk/bin/dart.exe'))
    if not exes:
        return None
    public = toolchains() / 'home' / 'pub'
    public.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PUB_CACHE=str(public))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / (name + '.dart')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([str(exes[0]), 'analyze', '--no-fatal-warnings', str(base)],
                               capture_output=True, env=env, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('regex_member', r"""class RegexMember {
  bool valid(String code) {
    return RegExp(r'^[A-Z]{3}$').hasMatch(code);
  }
}
""", [('valid', 3, 'regex', ['pattern_all'])], {'pattern_all': r"""class RegexMember {
static final RegExp _ghost_rx_3_12 = RegExp(r'^[A-Z]{3}$');

  bool valid(String code) {
    return _ghost_rx_3_12.hasMatch(code);
  }
}
"""}),
    ('regex_extension', r"""extension X on String {
  bool isCode() {
    return RegExp(r'^[a-z]+$').hasMatch(this);
  }
}
""", [('isCode', 3, 'regex', ['pattern_all'])], {'pattern_all': r"""final RegExp _ghost_rx_3_12 = RegExp(r'^[a-z]+$');

extension X on String {
  bool isCode() {
    return _ghost_rx_3_12.hasMatch(this);
  }
}
"""}),
    ('regex_top_level', r"""bool topRegex(String code) {
  return RegExp(r'^[a-z]+$').hasMatch(code);
}
""", [('topRegex', 2, 'regex', ['pattern_all'])], {'pattern_all': r"""final RegExp _ghost_rx_2_10 = RegExp(r'^[a-z]+$');

bool topRegex(String code) {
  return _ghost_rx_2_10.hasMatch(code);
}
"""}),
    ('regex_local', r"""bool outer(String code) {
  bool inner(String text) {
    return RegExp('''^[A-Z]+\$''').hasMatch(text);
  }
  return inner(code);
}
""", [('inner', 3, 'regex', ['pattern_all'])], {'pattern_all': r"""bool outer(String code) {
final RegExp _ghost_rx_3_12 = RegExp('''^[A-Z]+\$''');

  bool inner(String text) {
    return _ghost_rx_3_12.hasMatch(text);
  }
  return inner(code);
}
"""}),
    ('regex_raw_double', r"""class RawDouble {
  bool spaced(String code) {
    return RegExp(r"\d+\s*").hasMatch(code);
  }
}
""", [('spaced', 3, 'regex', ['pattern_all'])], {'pattern_all': r"""class RawDouble {
static final RegExp _ghost_rx_3_12 = RegExp(r"\d+\s*");

  bool spaced(String code) {
    return _ghost_rx_3_12.hasMatch(code);
  }
}
"""}),
    ('regex_escaped_dollar', r"""bool escaped(String code) {
  return RegExp('^[a-z]+\$').hasMatch(code);
}
""", [('escaped', 2, 'regex', ['pattern_all'])], {'pattern_all': r"""final RegExp _ghost_rx_2_10 = RegExp('^[a-z]+\$');

bool escaped(String code) {
  return _ghost_rx_2_10.hasMatch(code);
}
"""}),
    ('regex_two_calls', r"""bool twoCalls(String code) {
  return RegExp(r'^a$').hasMatch(code) && RegExp(r'\d+').hasMatch(code);
}
""", [('twoCalls', 2, 'regex', ['pattern_2_10', 'pattern_2_43', 'pattern_all'])], {
        'pattern_2_10': r"""final RegExp _ghost_rx_2_10 = RegExp(r'^a$');

final RegExp _ghost_rx_2_43 = RegExp(r'\d+');

bool twoCalls(String code) {
  return _ghost_rx_2_10.hasMatch(code) && RegExp(r'\d+').hasMatch(code);
}
""",
        'pattern_2_43': r"""final RegExp _ghost_rx_2_10 = RegExp(r'^a$');

final RegExp _ghost_rx_2_43 = RegExp(r'\d+');

bool twoCalls(String code) {
  return RegExp(r'^a$').hasMatch(code) && _ghost_rx_2_43.hasMatch(code);
}
""",
        'pattern_all': r"""final RegExp _ghost_rx_2_10 = RegExp(r'^a$');

final RegExp _ghost_rx_2_43 = RegExp(r'\d+');

bool twoCalls(String code) {
  return _ghost_rx_2_10.hasMatch(code) && _ghost_rx_2_43.hasMatch(code);
}
"""}),
    ('inv_trim_foreach', r"""int trimLoop(String prefix, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += prefix.trim().length + item.length;
  }
  return n;
}
""", [('trimLoop', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""int trimLoop(String prefix, List<String> items) {
  var n = 0;
  final _ghost_invariant_3 = prefix.trim();
  for (final item in items) {
    n += _ghost_invariant_3.length + item.length;
  }
  return n;
}
"""}),
    ('inv_lower_while', r"""String lowerJoin(String prefix, List<String> items) {
  final out = StringBuffer();
  var i = 0;
  while (i < items.length) {
    out.write(prefix.toLowerCase());
    out.write(items[i]);
    i++;
  }
  return out.toString();
}
""", [('lowerJoin', 4, 'invariant', ['invariant_4'])], {'invariant_4': r"""String lowerJoin(String prefix, List<String> items) {
  final out = StringBuffer();
  var i = 0;
  final _ghost_invariant_4 = prefix.toLowerCase();
  while (i < items.length) {
    out.write(_ghost_invariant_4);
    out.write(items[i]);
    i++;
  }
  return out.toString();
}
"""}),
    ('inv_upper_for', r"""String upperJoin(String prefix, List<String> items) {
  final out = StringBuffer();
  for (var i = 0; i < items.length; i++) {
    out.write(prefix.toUpperCase());
    out.write(items[i]);
  }
  return out.toString();
}
""", [('upperJoin', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""String upperJoin(String prefix, List<String> items) {
  final out = StringBuffer();
  final _ghost_invariant_3 = prefix.toUpperCase();
  for (var i = 0; i < items.length; i++) {
    out.write(_ghost_invariant_3);
    out.write(items[i]);
  }
  return out.toString();
}
"""}),
    ('inv_tostring_foreach', r"""String label(int count, List<String> items) {
  final out = StringBuffer();
  for (final item in items) {
    out.write(count.toString());
    out.write(item);
  }
  return out.toString();
}
""", [('label', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""String label(int count, List<String> items) {
  final out = StringBuffer();
  final _ghost_invariant_3 = count.toString();
  for (final item in items) {
    out.write(_ghost_invariant_3);
    out.write(item);
  }
  return out.toString();
}
"""}),
    ('inv_int_parse', r"""int parseInts(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += int.parse(text) + item.length;
  }
  return n;
}
""", [('parseInts', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""int parseInts(String text, List<String> items) {
  var n = 0;
  final _ghost_invariant_3 = int.parse(text);
  for (final item in items) {
    n += _ghost_invariant_3 + item.length;
  }
  return n;
}
"""}),
    ('inv_double_parse', r"""double parseDoubles(String text, List<String> items) {
  double total = 0;
  for (final item in items) {
    total += double.parse(text) + item.length;
  }
  return total;
}
""", [('parseDoubles', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""double parseDoubles(String text, List<String> items) {
  double total = 0;
  final _ghost_invariant_3 = double.parse(text);
  for (final item in items) {
    total += _ghost_invariant_3 + item.length;
  }
  return total;
}
"""}),
    ('inv_num_parse', r"""num parseNums(String text, List<String> items) {
  num total = 0;
  for (final item in items) {
    total += num.parse(text) + item.length;
  }
  return total;
}
""", [('parseNums', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""num parseNums(String text, List<String> items) {
  num total = 0;
  final _ghost_invariant_3 = num.parse(text);
  for (final item in items) {
    total += _ghost_invariant_3 + item.length;
  }
  return total;
}
"""}),
    ('inv_datetime_parse', r"""int parseDates(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += DateTime.parse(text).year + item.length;
  }
  return n;
}
""", [('parseDates', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""int parseDates(String text, List<String> items) {
  var n = 0;
  final _ghost_invariant_3 = DateTime.parse(text);
  for (final item in items) {
    n += _ghost_invariant_3.year + item.length;
  }
  return n;
}
"""}),
    ('inv_uri_parse', r"""int parseUris(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += Uri.parse(text).path.length + item.length;
  }
  return n;
}
""", [('parseUris', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""int parseUris(String text, List<String> items) {
  var n = 0;
  final _ghost_invariant_3 = Uri.parse(text);
  for (final item in items) {
    n += _ghost_invariant_3.path.length + item.length;
  }
  return n;
}
"""}),
    ('inv_literal_arg', r"""int parseLiteral(List<String> items) {
  var n = 0;
  for (final item in items) {
    n += int.parse('42') + item.length;
  }
  return n;
}
""", [('parseLiteral', 3, 'invariant', ['invariant_3'])], {'invariant_3': r"""int parseLiteral(List<String> items) {
  var n = 0;
  final _ghost_invariant_3 = int.parse('42');
  for (final item in items) {
    n += _ghost_invariant_3 + item.length;
  }
  return n;
}
"""}),
    ('neg_dynamic_pattern', r"""bool dynamicPattern(String pattern, String code) {
  return RegExp(pattern).hasMatch(code);
}
""", [], {}),
    ('neg_interpolated_pattern', r"""bool interpolatedPattern(String prefix, String code) {
  return RegExp('^$prefix[0-9]+\$').hasMatch(code);
}
""", [], {}),
    ('neg_concatenated_pattern', r"""bool concatenatedPattern(String prefix, String code) {
  return RegExp('^' + prefix).hasMatch(code);
}
""", [], {}),
    ('neg_named_arg', r"""int namedParse(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += int.parse(text, radix: 10) + item.length;
  }
  return n;
}
""", [], {}),
    ('neg_two_args', r"""bool twoArgs(String code) {
  return RegExp(r'^[a-z]+$', caseSensitive: false).hasMatch(code);
}
""", [], {}),
    ('neg_new_regexp', r"""bool rebuilt(String code) {
  return new RegExp(r'^a$').hasMatch(code) && RegExp(r'^b$').hasMatch(code);
}
""", [], {}),
    ('neg_shadow_class', r"""class RegExp {
  final String p;
  RegExp(this.p);
  bool hasMatch(String s) => s.contains(p);
}

bool shadowed(String code) {
  return RegExp(r'^[a-z]+$').hasMatch(code);
}
""", [], {}),
    ('neg_top_level_closure', r"""final bool Function(String) matcher = (String code) {
  return RegExp(r'^[a-z]+$').hasMatch(code);
};
""", [], {}),
    ('neg_construct_in_getter', r"""class GetterRx {
  bool get anyCode => RegExp(r'^[a-z]+$').hasMatch('abc');
}
""", [], {}),
    ('neg_already_hoisted', r"""class Cached {
  static final RegExp cached = RegExp(r'^[a-z]+$');
  bool valid(String code) {
    return cached.hasMatch(code);
  }
}
""", [], {}),
    ('neg_loop_variable', r"""String loopVariable(List<String> items) {
  final out = StringBuffer();
  for (final item in items) {
    out.write(item.trim());
  }
  return out.toString();
}
""", [], {}),
    ('neg_written_name', r"""String writtenName(String prefix, List<String> items) {
  final out = StringBuffer();
  for (final item in items) {
    out.write(prefix.trim());
    prefix = item;
  }
  return out.toString();
}
""", [], {}),
    ('neg_passed_to_call', r"""void normalize(String value) {}

String passedToCall(String prefix, List<String> items) {
  final out = StringBuffer();
  for (final item in items) {
    out.write(prefix.trim());
    out.write(item);
    normalize(prefix);
  }
  return out.toString();
}
""", [], {}),
    ('neg_unproved_receiver', r"""int indexedReceiver(String prefix, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += prefix[0].trim().length + item.length;
  }
  return n;
}
""", [], {}),
    ('neg_file_defined_type', r"""class DateTime {
  static DateTime parse(String s) {
    return DateTime();
  }
  int get year => 0;
}

int customLoop(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += DateTime.parse(text).year + item.length;
  }
  return n;
}
""", [], {}),
    ('neg_member_write', r"""class WrittenField {
  String prefix = ' a ';
  void reset() {
    prefix = 'b';
  }
  int count(List<String> items) {
    var n = 0;
    for (final item in items) {
      n += prefix.trim().length + item.length;
    }
    return n;
  }
}
""", [], {}),
    ('neg_untyped_final_receiver', r"""int untypedReceiver(String prefix, List<String> items) {
  final p = prefix;
  var n = 0;
  for (final item in items) {
    n += p.trim().length + item.length;
  }
  return n;
}
""", [], {}),
    ('neg_empty_loop', r"""int emptyLoop(String prefix, List<String> items) {
  var n = 0;
  for (var i = 0; i < items.length; i++) {}
  return n + prefix.trim().length;
}
""", [], {}),
    ('neg_outside_loop', r"""int outsideLoop(String prefix, List<String> items) {
  var n = 0;
  final first = prefix.trim();
  for (final item in items) {
    n += item.length;
  }
  return n + first.length;
}
""", [], {}),
    ('neg_boundary_calls', r"""int boundaryCalls(String text, List<String> items) {
  var n = 0;
  for (final item in items) {
    n += text.padLeft(4).length + item.length;
    n += (int.tryParse(text) ?? 0) + item.length;
    n += (DateTime.tryParse(text) == null ? 0 : 1) + item.length;
    n += (Uri.tryParse(text) == null ? 0 : 1) + item.length;
  }
  return n;
}
""", [], {}),
    ('neg_arrow_function', r"""bool arrowRegex(String code) => RegExp(r'^a$').hasMatch(code);
""", [], {}),
]

MALFORMED = [
    r"""bool f() {
  return RegExp(r'open).hasMatch('x');
}
""",
    r"""final s = 'open;
""",
    r"""final s = '''
open
""",
    r"""/* open
void f() {}
""",
    r"""/* outer /* inner */ still open
void f() {}
""",
    "final s = '$" + "{name;",
    r"""int f() {
  return (1 + 2;
}
""",
    r"""void f() {
  return;
""",
    r"""void f() {}
}
""",
]


class Dart(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = dart.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_original_and_patched_fixtures_analyze(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['f%d_%s' % (k, name)] = src
            for variant, text in patched.items():
                sources['f%d_%s_%s' % (k, name, variant)] = text
        result = dart_analyzes(sources)
        if result is None:
            self.skipTest('no Dart SDK in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_construct_patches_report_nothing_again(self):
        for name, src, _, patched in CASES:
            if 'pattern_all' in patched:
                with self.subTest(name):
                    self.assertEqual(dart.discover(patched['pattern_all']), [])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in MALFORMED:
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                dart.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
