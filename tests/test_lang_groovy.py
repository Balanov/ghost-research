"""Groovy: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a complete source file
scanned as written, so a fixture line N is line N of the scanned source.
The compile test builds every fixture and every patched fixture as a real
Groovy source in ONE groovyc invocation, so a patch that only looks right
fails.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import groovy


def _toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent / '.toolchains'))


def _groovy_toolchain():
    tc = _toolchains()
    exes = sorted(tc.glob('groovy/groovy-*/bin/groovyc.bat')) or sorted(
        tc.glob('groovy*/groovy-*/bin/groovyc.bat'))
    jdks = sorted(tc.glob('jdk21/jdk-*'))
    if not exes or not jdks:
        return None
    return exes[0], jdks[0]


def compiles_with_groovyc(exe, jdk, sources):
    """sources: {file base name: Groovy source}. None when the compiler is missing."""
    env = dict(os.environ, JAVA_HOME=str(jdk))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        out = base / 'out'
        out.mkdir()
        for name, text in sources.items():
            (base / (name + '.groovy')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([str(exe), '-d', str(out),
                                *sorted(n + '.groovy' for n in sources)],
                               cwd=str(base), env=env, capture_output=True, timeout=1200)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('pattern_member', '''import java.util.regex.Pattern

class PatternMember {
    def valid(String code) {
        return Pattern.compile("[A-Z]{3}").matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternMember {
private static final Pattern _ghost_rx_5_16 = Pattern.compile("[A-Z]{3}");

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_single_quote', '''import java.util.regex.Pattern

class PatternSingle {
    def valid(String code) {
        return Pattern.compile('^[A-Z]{3}$').matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternSingle {
private static final Pattern _ghost_rx_5_16 = Pattern.compile('^[A-Z]{3}$');

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_triple_quote', '''import java.util.regex.Pattern

class PatternTriple {
    def valid(String code) {
        return Pattern.compile("""[0-9]+""").matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternTriple {
private static final Pattern _ghost_rx_5_16 = Pattern.compile("""[0-9]+""");

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_trait', '''import java.util.regex.Pattern

trait PatternTrait {
    def valid(String code) {
        return Pattern.compile('^[a-z]+$').matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

trait PatternTrait {
private static final Pattern _ghost_rx_5_16 = Pattern.compile('^[a-z]+$');

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_typed_method', '''import java.util.regex.Pattern

class PatternTyped {
    static boolean valid(String code) {
        return Pattern.compile('^[a-z]+$').matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternTyped {
private static final Pattern _ghost_rx_5_16 = Pattern.compile('^[a-z]+$');

    static boolean valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_wildcard_import', '''import java.util.regex.*

class PatternWild {
    def valid(String code) {
        return Pattern.compile('^[a-z]+$').matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.*

class PatternWild {
private static final Pattern _ghost_rx_5_16 = Pattern.compile('^[a-z]+$');

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('pattern_local_anon', '''import java.util.regex.Pattern

class PatternAnon {
    def outer() {
        def r = new Runnable() {
            void run() {
                Pattern.compile('^x$').matcher("x").matches()
            }
        }
        r.run()
    }
}
''', [('run', 7, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternAnon {
    def outer() {
        def r = new Runnable() {
final Pattern _ghost_rx_7_17 = Pattern.compile('^x$');

            void run() {
                _ghost_rx_7_17.matcher("x").matches()
            }
        }
        r.run()
    }
}
'''}),
    ('pattern_in_closure_call', '''import java.util.regex.Pattern

class PatternClosureCall {
    def valid(String code, List items) {
        def out = new StringBuilder();
        each(items) {
            out.append(Pattern.compile('^[a-z]+$').matcher(code).matches())
        }
        return out.toString()
    }
}
''', [('valid', 7, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternClosureCall {
private static final Pattern _ghost_rx_7_24 = Pattern.compile('^[a-z]+$');

    def valid(String code, List items) {
        def out = new StringBuilder();
        each(items) {
            out.append(_ghost_rx_7_24.matcher(code).matches())
        }
        return out.toString()
    }
}
'''}),
    ('pattern_fully_qualified_negative_import', '''import java.util.regex.Pattern

class PatternFqn {
    def valid(String code) {
        return java.util.regex.Pattern.compile('^[a-z]+$').matcher(code).matches()
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import java.util.regex.Pattern

class PatternFqn {
private static final Pattern _ghost_rx_5_16 = Pattern.compile('^[a-z]+$');

    def valid(String code) {
        return _ghost_rx_5_16.matcher(code).matches()
    }
}
'''}),
    ('invariant_lower', '''class InvLowerG {
    def join(String lead, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(lead.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [('join', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvLowerG {
    def join(String lead, List rows) {
        def out = new StringBuilder()
        def _ghost_invariant_4 = lead.toLowerCase()
        for (item in rows) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_upper_while', '''class InvUpperG {
    def join(String shoutText, List rows) {
        def out = new StringBuilder()
        int index = 0
        while (index < 3) {
            out.append(shoutText.toUpperCase()).append(rows[index])
            index++
        }
        return out.toString()
    }
}
''', [('join', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''class InvUpperG {
    def join(String shoutText, List rows) {
        def out = new StringBuilder()
        int index = 0
        def _ghost_invariant_5 = shoutText.toUpperCase()
        while (index < 3) {
            out.append(_ghost_invariant_5).append(rows[index])
            index++
        }
        return out.toString()
    }
}
'''}),
    ('invariant_trim', '''class InvTrimG {
    def trimJoin(String tailText, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(tailText.trim()).append(item)
        }
        return out.toString()
    }
}
''', [('trimJoin', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvTrimG {
    def trimJoin(String tailText, List rows) {
        def out = new StringBuilder()
        def _ghost_invariant_4 = tailText.trim()
        for (item in rows) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_size', '''class InvSizeG {
    def count(List keys, List rows) {
        int total = 0
        for (item in rows) {
            total += keys.size()
        }
        return total
    }
}
''', [('count', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvSizeG {
    def count(List keys, List rows) {
        int total = 0
        def _ghost_invariant_4 = keys.size()
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_length', '''class InvLengthG {
    def measure(String lead, List rows) {
        int total = 0
        for (item in rows) {
            total += lead.length()
        }
        return total
    }
}
''', [('measure', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvLengthG {
    def measure(String lead, List rows) {
        int total = 0
        def _ghost_invariant_4 = lead.length()
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_is_empty', '''class InvEmptyG {
    def flag(String lead, List rows) {
        int count = 0
        for (item in rows) {
            if (lead.isEmpty()) {
                count += 1
            }
        }
        return count
    }
}
''', [('flag', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvEmptyG {
    def flag(String lead, List rows) {
        int count = 0
        def _ghost_invariant_4 = lead.isEmpty()
        for (item in rows) {
            if (_ghost_invariant_4) {
                count += 1
            }
        }
        return count
    }
}
'''}),
    ('invariant_to_string', '''class InvToStringG {
    def label(int count, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(count.toString()).append(item)
        }
        return out.toString()
    }
}
''', [('label', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvToStringG {
    def label(int count, List rows) {
        def out = new StringBuilder()
        def _ghost_invariant_4 = count.toString()
        for (item in rows) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_parse_int', '''class InvParseIntG {
    def parse(String amountText, List rows) {
        int total = 0
        for (item in rows) {
            total += Integer.parseInt(amountText)
        }
        return total
    }
}
''', [('parse', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvParseIntG {
    def parse(String amountText, List rows) {
        int total = 0
        def _ghost_invariant_4 = Integer.parseInt(amountText)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_parse_long', '''class InvParseLongG {
    def parse(String longText, List rows) {
        def total = 0L
        for (item in rows) {
            total += Long.parseLong(longText)
        }
        return total
    }
}
''', [('parse', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvParseLongG {
    def parse(String longText, List rows) {
        def total = 0L
        def _ghost_invariant_4 = Long.parseLong(longText)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_parse_double', '''class InvParseDoubleG {
    def parse(String ratioText, List rows) {
        def total = 0.0
        for (item in rows) {
            total += Double.parseDouble(ratioText)
        }
        return total
    }
}
''', [('parse', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvParseDoubleG {
    def parse(String ratioText, List rows) {
        def total = 0.0
        def _ghost_invariant_4 = Double.parseDouble(ratioText)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_abs', '''class InvMathAbsG {
    def calc(int delta, List rows) {
        def total = 0
        for (item in rows) {
            total += Math.abs(delta)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathAbsG {
    def calc(int delta, List rows) {
        def total = 0
        def _ghost_invariant_4 = Math.abs(delta)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_sqrt', '''class InvMathSqrtG {
    def calc(double value, List rows) {
        def total = 0.0
        for (item in rows) {
            total += Math.sqrt(value)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathSqrtG {
    def calc(double value, List rows) {
        def total = 0.0
        def _ghost_invariant_4 = Math.sqrt(value)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_floor', '''class InvMathFloorG {
    def calc(double value, List rows) {
        def total = 0.0
        for (item in rows) {
            total += Math.floor(value)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathFloorG {
    def calc(double value, List rows) {
        def total = 0.0
        def _ghost_invariant_4 = Math.floor(value)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_ceil', '''class InvMathCeilG {
    def calc(double value, List rows) {
        def total = 0.0
        for (item in rows) {
            total += Math.ceil(value)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathCeilG {
    def calc(double value, List rows) {
        def total = 0.0
        def _ghost_invariant_4 = Math.ceil(value)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_round', '''class InvMathRoundG {
    def calc(double value, List rows) {
        def total = 0L
        for (item in rows) {
            total += Math.round(value)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathRoundG {
    def calc(double value, List rows) {
        def total = 0L
        def _ghost_invariant_4 = Math.round(value)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_max', '''class InvMathMaxG {
    def calc(int count, List rows) {
        def total = 0
        for (item in rows) {
            total += Math.max(count, 1)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathMaxG {
    def calc(int count, List rows) {
        def total = 0
        def _ghost_invariant_4 = Math.max(count, 1)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_math_min', '''class InvMathMinG {
    def calc(int count, List rows) {
        def total = 0
        for (item in rows) {
            total += Math.min(count, 10)
        }
        return total
    }
}
''', [('calc', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvMathMinG {
    def calc(int count, List rows) {
        def total = 0
        def _ghost_invariant_4 = Math.min(count, 10)
        for (item in rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('neg_dynamic', '''import java.util.regex.Pattern

class NegDynamicG {
    def valid(String code, String pattern) {
        return Pattern.compile(pattern).matcher(code).matches()
    }
}
''', [], {}),
    ('neg_concat', '''import java.util.regex.Pattern

class NegConcatG {
    def compile(String tail) {
        return Pattern.compile("^" + tail)
    }
}
''', [], {}),
    ('neg_two_args', '''import java.util.regex.Pattern

class NegTwoArgsG {
    def valid(String code) {
        return Pattern.compile("[a-z]+", 2).matcher(code).matches()
    }
}
''', [], {}),
    ('neg_gstring', '''import java.util.regex.Pattern

class NegGStringG {
    def valid(String code, String word) {
        return Pattern.compile("^$word").matcher(code).matches()
    }
}
''', [], {}),
    ('neg_gstring_triple', '''import java.util.regex.Pattern

class NegGStringTripleG {
    def valid(String code, String word) {
        return Pattern.compile("""^${word.trim()}""").matcher(code).matches()
    }
}
''', [], {}),
    ('neg_gstring_nested_quotes', '''import java.util.regex.Pattern

class NegGStringNestedG {
    def valid(String code, String word) {
        return Pattern.compile("^${word.replace('a', 'b')}").matcher(code).matches()
    }
}
''', [], {}),
    ('neg_own_pattern', '''class Pattern {
    static Object compile(String p) { return p }
}

class NegOwnPatternG {
    boolean valid(String code) {
        return Pattern.compile("[a-z]+") != null
    }
}
''', [], {}),
    ('neg_interface', '''import java.util.regex.Pattern

interface NegIfaceG {
    default boolean valid(String code) {
        return Pattern.compile('^[a-z]+$').matcher(code).matches()
    }
}
''', [], {}),
    ('neg_already_hoisted', '''import java.util.regex.Pattern

class NegHoistedG {
    private static final Pattern cached = Pattern.compile('^[A-Z]{3}$')

    def valid(String code) {
        return cached.matcher(code).matches()
    }
}
''', [], {}),
    ('neg_script_top_method', '''import java.util.regex.Pattern

def valid(String code) {
    return Pattern.compile('^[a-z]+$').matcher(code).matches()
}
''', [], {}),
    ('neg_script_closure', '''import java.util.regex.Pattern

def closure = { String code ->
    return Pattern.compile('^[a-z]+$').matcher(code).matches()
}
''', [], {}),
    ('neg_script_call_closure_first', '''import java.util.regex.Pattern

withRetry("x") {
    return Pattern.compile('^[a-z]+$').matcher("x").matches()
}
''', [], {}),
    ('neg_loop_variable', '''class NegLoopVarG {
    def join(List prefixes) {
        def out = new StringBuilder()
        for (prefix in prefixes) {
            out.append(prefix.toLowerCase())
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_written_after_loop', '''class NegWrittenAfterG {
    def join(List rows) {
        def current = "a"
        def out = new StringBuilder()
        for (item in rows) {
            out.append(current.trim())
        }
        current = "done"
        return out.toString()
    }
}
''', [], {}),
    ('neg_written_in_loop', '''class NegWrittenInsideG {
    def join(List rows) {
        def current = "a"
        def out = new StringBuilder()
        for (item in rows) {
            out.append(current.toUpperCase())
            current = item
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_compound_write', '''class NegCompoundG {
    def join(List rows) {
        def current = "a"
        def out = new StringBuilder()
        for (item in rows) {
            out.append(current.trim())
            current += item
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_shift_append_is_write', '''class NegShiftG {
    def fill(List rows) {
        def buffer = []
        int count = 0
        for (item in rows) {
            buffer << item
            count += buffer.size()
        }
        return count
    }
}
''', [], {}),
    ('neg_passed_to_call', '''class NegPassedG {
    def join(String lead, List rows) {
        println(lead)
        def out = new StringBuilder()
        for (item in rows) {
            out.append(lead.trim()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_receiver_elsewhere', '''class NegReceiverG {
    def join(String lead, List rows) {
        def size = lead.hashCode()
        def out = new StringBuilder()
        for (item in rows) {
            out.append(lead.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_receiver_type_not_proved', '''class MeterG {
    def reading() { return 1 }
}

class NegMeterG {
    def measure(MeterG meter, List rows) {
        int total = 0
        for (item in rows) {
            total += meter.reading()
        }
        return total
    }
}
''', [], {}),
    ('neg_qualified_receiver', '''class BoxG {
    String label = "x"
}

class NegQualifiedG {
    def join(BoxG box, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(box.label.trim()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_member_write', '''class HolderG {
    String text = ""
    String toLowerCase() { text.toLowerCase() }
}

class NegMemberWriteG {
    def rewrite(HolderG holder, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            holder.text = item
            out.append(holder.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_declared_after_loop', '''class NegLaterG {
    def build(List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(later.trim()).append(item)
        }
        return out.toString()
    }

    private String later = "x"
}
''', [], {}),
    ('neg_declared_inside_loop', '''class NegInnerG {
    def build(String lead, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            def local = lead + item
            out.append(local.trim()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_empty_loop', '''class NegEmptyG {
    def nothing(String lead, List rows) {
        for (item in rows) {
        }
    }
}
''', [], {}),
    ('neg_braceless_for', '''class NegBracelessG {
    def build(String lead, List rows) {
        def out = new StringBuilder()
        for (item in rows) println item
        if (lead != null) {
            out.append(lead.trim())
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_method_with_argument', '''class NegArgG {
    def swap(String lead, List rows) {
        def out = new StringBuilder()
        for (item in rows) {
            out.append(lead.replace("a", "b")).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_file_defines_math', '''class Math {
    static int abs(int x) { return x }
}

class NegOwnMathG {
    def total(int delta, List rows) {
        int sum = 0
        for (item in rows) {
            sum += Math.abs(delta)
        }
        return sum
    }
}
''', [], {}),
    ('neg_block_comment', '''class NegCommentG {
    def nothing(String lead, List rows) {
        /* Pattern.compile('x') on lead.trim() */
        def out = new StringBuilder()
        for (item in rows) {
            out.append(item)
        }
        return out.toString()
    }
}
''', [], {}),
]


def unit(name, text):
    """Give a fixture its own package so equal top-level names never collide."""
    if re.match(r'^\s*package\s', text):
        return re.sub(r'^(\s*package\s+)\S+', r'\g<1>' + name, text, count=1)
    return 'package %s\n\n' % name + text


class Groovy(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = groovy.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_full_patches_report_nothing_again(self):
        for name, src, want, patched in CASES:
            for variant, text in patched.items():
                if not (variant.endswith('_all') or variant.startswith('invariant_')):
                    continue
                with self.subTest(name=name, variant=variant):
                    got = [(s.name, s.line, s.family, sorted(s.variants)) for s in groovy.discover(text)]
                    self.assertEqual(got, [])

    def test_original_and_patched_fixtures_compile(self):
        tool = _groovy_toolchain()
        if tool is None:
            self.skipTest('no Groovy compiler in .toolchains')
        sources = {}
        for k, (name, src, want, patched) in enumerate(CASES):
            sources['Orig%d' % k] = unit('orig%d' % k, src)
            for variant, text in patched.items():
                key = 'Patch%d%s' % (k, variant.replace('_', ''))
                sources[key] = unit(key.lower(), text)
        exe, jdk = tool
        ok, output = compiles_with_groovyc(exe, jdk, sources)
        self.assertTrue(ok, output)

    def test_division_is_not_taken_for_a_slashy_string(self):
        src = ('class DivisionG {\n'
               '    def half(int total) {\n'
               '        return total / 2\n'
               '    }\n'
               '    def ratio(double total, double parts) {\n'
               '        return total / parts\n'
               '    }\n'
               '}\n')
        self.assertEqual(groovy.discover(src), [])

    def test_slashy_strings_are_skipped_as_unsupported(self):
        for src in ("import java.util.regex.Pattern\ndef p = /^[a-z]+$/\n",
                    "import java.util.regex.Pattern\ndef p = $/^[a-z]+$/\n",
                    "class A { def f(String s) { return s =~ /x/ } }\n",
                    "class A { def f(String s) { return ~/'x'/ } }\n"):
            with self.subTest(src=src), self.assertRaises(LexError):
                groovy.discover(src)

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('class A { def f() { String s = "open } }\n',
                    "class A { def f() { String s = 'open } }\n",
                    'class A { def f() {\n',
                    'class A { def f() { } } }\n',
                    'class A { /* open comment\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                groovy.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
