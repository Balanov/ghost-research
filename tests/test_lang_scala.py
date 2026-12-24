"""Scala: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a complete source file
scanned as written, so a fixture line N is line N of the scanned source.
The compile test builds every fixture and every patched fixture as a real
Scala source in ONE scalac invocation, so a patch that only looks right fails.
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
from ghostscan.langs import scala


def _toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent / '.toolchains'))


def _scala_toolchain():
    tc = _toolchains()
    exes = sorted(tc.glob('scala3/scala3-*/bin/scalac.bat'))
    jdks = sorted(tc.glob('jdk21/jdk-*'))
    if not exes or not jdks:
        return None
    return exes[0], jdks[0]


def compiles_with_scalac(exe, jdk, sources):
    """sources: {file base name: Scala source}. None when the compiler is missing."""
    env = dict(os.environ, JAVA_HOME=str(jdk))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        out = base / 'out'
        out.mkdir()
        for name, text in sources.items():
            (base / (name + '.scala')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([str(exe), '-d', str(out),
                                *sorted(n + '.scala' for n in sources)],
                               cwd=str(base), env=env, capture_output=True, timeout=1200)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('regex_member', '''import scala.util.matching.Regex

class RxMember {
    def valid(code: String): Boolean = {
        return new Regex("^[A-Z]{3}$").matches(code)
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

class RxMember {
private val _ghost_rx_5_16 = new Regex("^[A-Z]{3}$")

    def valid(code: String): Boolean = {
        return _ghost_rx_5_16.matches(code)
    }
}
'''}),
    ('regex_object', '''import scala.util.matching.Regex

object RxObject {
    def valid(code: String): Boolean = {
        return new Regex("^[a-z]+$").matches(code)
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

object RxObject {
private val _ghost_rx_5_16 = new Regex("^[a-z]+$")

    def valid(code: String): Boolean = {
        return _ghost_rx_5_16.matches(code)
    }
}
'''}),
    ('regex_trait', '''import scala.util.matching.Regex

trait RxTrait {
    def valid(code: String): Boolean = {
        return new Regex("^[A-Z]{3}$").matches(code)
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

trait RxTrait {
private val _ghost_rx_5_16 = new Regex("^[A-Z]{3}$")

    def valid(code: String): Boolean = {
        return _ghost_rx_5_16.matches(code)
    }
}
'''}),
    ('regex_top_level', '''import scala.util.matching.Regex

def topRegex(code: String): Boolean = {
    return new Regex("^[a-z]+$").matches(code)
}
''', [('topRegex', 4, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

private val _ghost_rx_4_12 = new Regex("^[a-z]+$")

def topRegex(code: String): Boolean = {
    return _ghost_rx_4_12.matches(code)
}
'''}),
    ('regex_top_level_packaged', '''package demo

import scala.util.matching.Regex

def packagedRegex(code: String): Boolean = {
    return new Regex("^[a-z]+$").matches(code)
}
''', [('packagedRegex', 6, 'regex', ['rx_all'])], {'rx_all': '''package demo

import scala.util.matching.Regex

private val _ghost_rx_6_12 = new Regex("^[a-z]+$")

def packagedRegex(code: String): Boolean = {
    return _ghost_rx_6_12.matches(code)
}
'''}),
    ('regex_local', '''import scala.util.matching.Regex

def outerLocal(code: String): Boolean = {
    def inner(code: String): Boolean = {
        return new Regex("^[A-Z]{3}$").matches(code)
    }
    return inner(code)
}
''', [('inner', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

def outerLocal(code: String): Boolean = {
val _ghost_rx_5_16 = new Regex("^[A-Z]{3}$")

    def inner(code: String): Boolean = {
        return _ghost_rx_5_16.matches(code)
    }
    return inner(code)
}
'''}),
    ('regex_raw_string', '''import scala.util.matching.Regex

object RxRaw {
    def digits(text: String): Boolean = {
        return new Regex("""[0-9]+""").matches(text)
    }
}
''', [('digits', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

object RxRaw {
private val _ghost_rx_5_16 = new Regex("""[0-9]+""")

    def digits(text: String): Boolean = {
        return _ghost_rx_5_16.matches(text)
    }
}
'''}),
    ('regex_wildcard_import', '''import scala.util.matching._

object RxWild {
    def valid(code: String): Boolean = {
        return new Regex("^[a-z]+$").matches(code)
    }
}
''', [('valid', 5, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching._

object RxWild {
private val _ghost_rx_5_16 = new Regex("^[a-z]+$")

    def valid(code: String): Boolean = {
        return _ghost_rx_5_16.matches(code)
    }
}
'''}),
    ('regex_with_char', '''import scala.util.matching.Regex

class RxChar {
    def valid(code: String): Boolean = {
        val marker = '$'
        return new Regex("^[a-z]+$").matches(code) && marker != 'x'
    }
}
''', [('valid', 6, 'regex', ['rx_all'])], {'rx_all': '''import scala.util.matching.Regex

class RxChar {
private val _ghost_rx_6_16 = new Regex("^[a-z]+$")

    def valid(code: String): Boolean = {
        val marker = '$'
        return _ghost_rx_6_16.matches(code) && marker != 'x'
    }
}
'''}),
    ('regex_pair', '''import scala.util.matching.Regex

class RxPair {
    def valid(code: String): Boolean = {
        val a = new Regex("^[a-z]+$").matches(code)
        val b = new Regex("^[0-9]+$").matches(code)
        return a && b
    }
}
''', [('valid', 5, 'regex', ['rx_5_17', 'rx_6_17', 'rx_all'])], {
        'rx_all': '''import scala.util.matching.Regex

class RxPair {
private val _ghost_rx_5_17 = new Regex("^[a-z]+$")

private val _ghost_rx_6_17 = new Regex("^[0-9]+$")

    def valid(code: String): Boolean = {
        val a = _ghost_rx_5_17.matches(code)
        val b = _ghost_rx_6_17.matches(code)
        return a && b
    }
}
''',
        'rx_5_17': '''import scala.util.matching.Regex

class RxPair {
private val _ghost_rx_5_17 = new Regex("^[a-z]+$")

private val _ghost_rx_6_17 = new Regex("^[0-9]+$")

    def valid(code: String): Boolean = {
        val a = _ghost_rx_5_17.matches(code)
        val b = new Regex("^[0-9]+$").matches(code)
        return a && b
    }
}
''',
        'rx_6_17': '''import scala.util.matching.Regex

class RxPair {
private val _ghost_rx_5_17 = new Regex("^[a-z]+$")

private val _ghost_rx_6_17 = new Regex("^[0-9]+$")

    def valid(code: String): Boolean = {
        val a = new Regex("^[a-z]+$").matches(code)
        val b = _ghost_rx_6_17.matches(code)
        return a && b
    }
}
''',
    }),
    ('invariant_lower_paren', '''class InvLower {
    def join(lead: String, items: List[String]): String = {
        val out = new StringBuilder()
        for (item <- items) {
            out.append(lead.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [('join', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvLower {
    def join(lead: String, items: List[String]): String = {
        val out = new StringBuilder()
        val _ghost_invariant_4 = lead.toLowerCase()
        for (item <- items) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_trim_while', '''class InvTrim {
    def trimJoin(tailText: String, items: List[String]): String = {
        val out = new StringBuilder()
        var index = 0
        while (index < items.size) {
            out.append(tailText.trim()).append(items(index))
            index += 1
        }
        return out.toString()
    }
}
''', [('trimJoin', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''class InvTrim {
    def trimJoin(tailText: String, items: List[String]): String = {
        val out = new StringBuilder()
        var index = 0
        val _ghost_invariant_5 = tailText.trim()
        while (index < items.size) {
            out.append(_ghost_invariant_5).append(items(index))
            index += 1
        }
        return out.toString()
    }
}
'''}),
    ('invariant_to_int', '''class InvToInt {
    def sum(countText: String, rows: List[String]): Int = {
        var total = 0
        for (item <- rows) {
            total += countText.toInt
        }
        return total
    }
}
''', [('sum', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvToInt {
    def sum(countText: String, rows: List[String]): Int = {
        var total = 0
        val _ghost_invariant_4 = countText.toInt
        for (item <- rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_length', '''class InvLength {
    def measure(prefixText: String, rows: List[String]): Int = {
        var total = 0
        for (item <- rows) {
            total += prefixText.length
        }
        return total
    }
}
''', [('measure', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvLength {
    def measure(prefixText: String, rows: List[String]): Int = {
        var total = 0
        val _ghost_invariant_4 = prefixText.length
        for (item <- rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_size', '''class InvSize {
    def count(keys: List[String], rows: List[String]): Int = {
        var total = 0
        for (item <- rows) {
            total += keys.size
        }
        return total
    }
}
''', [('count', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvSize {
    def count(keys: List[String], rows: List[String]): Int = {
        var total = 0
        val _ghost_invariant_4 = keys.size
        for (item <- rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_is_empty_paren', '''class InvEmpty {
    def flag(prefixText: String, rows: List[String]): Int = {
        var count = 0
        for (item <- rows) {
            if (prefixText.isEmpty()) {
                count += 1
            }
        }
        return count
    }
}
''', [('flag', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvEmpty {
    def flag(prefixText: String, rows: List[String]): Int = {
        var count = 0
        val _ghost_invariant_4 = prefixText.isEmpty()
        for (item <- rows) {
            if (_ghost_invariant_4) {
                count += 1
            }
        }
        return count
    }
}
'''}),
    ('invariant_upper_parenless', '''class InvUpper {
    def shout(headText: String, rows: List[String]): String = {
        val out = new StringBuilder()
        for (item <- rows) {
            out.append(headText.toUpperCase).append(item)
        }
        return out.toString()
    }
}
''', [('shout', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvUpper {
    def shout(headText: String, rows: List[String]): String = {
        val out = new StringBuilder()
        val _ghost_invariant_4 = headText.toUpperCase
        for (item <- rows) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_to_long', '''class InvToLong {
    def widen(bigText: String, rows: List[String]): Long = {
        var total = 0L
        for (item <- rows) {
            total += bigText.toLong
        }
        return total
    }
}
''', [('widen', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvToLong {
    def widen(bigText: String, rows: List[String]): Long = {
        var total = 0L
        val _ghost_invariant_4 = bigText.toLong
        for (item <- rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('invariant_to_double', '''class InvToDouble {
    def scale(ratioText: String, rows: List[String]): Double = {
        var total = 0.0
        for (item <- rows) {
            total += ratioText.toDouble
        }
        return total
    }
}
''', [('scale', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvToDouble {
    def scale(ratioText: String, rows: List[String]): Double = {
        var total = 0.0
        val _ghost_invariant_4 = ratioText.toDouble
        for (item <- rows) {
            total += _ghost_invariant_4
        }
        return total
    }
}
'''}),
    ('neg_dynamic', '''import scala.util.matching.Regex

class NegDynamic {
    def valid(code: String, pattern: String): Boolean = {
        return new Regex(pattern).matches(code)
    }
}
''', [], {}),
    ('neg_two_args', '''import scala.util.matching.Regex

class NegTwoArgs {
    def valid(code: String): Boolean = {
        return new Regex("^[a-z]+$", "g").matches(code)
    }
}
''', [], {}),
    ('neg_concat', '''import scala.util.matching.Regex

class NegConcat {
    def compile(tail: String): Regex = {
        return new Regex("^" + tail)
    }
}
''', [], {}),
    ('neg_named_arg', '''import scala.util.matching.Regex

class NegNamed {
    def valid(code: String): Boolean = {
        return new Regex(regex = "^[a-z]+$").matches(code)
    }
}
''', [], {}),
    ('neg_own_regex', '''class Regex(val pattern: String) {
    def matches(code: String): Boolean = code == pattern
}

class NegOwnRegex {
    def valid(code: String): Boolean = {
        return new Regex("^[a-z]+$").matches(code)
    }
}
''', [], {}),
    ('neg_expression_body', '''import scala.util.matching.Regex

class NegExprBody {
    def valid(code: String): Boolean = new Regex("^[a-z]+$").matches(code)
}
''', [], {}),
    ('neg_brace_next_line', '''import scala.util.matching.Regex

class NegBraceNext {
    def valid(code: String): Boolean =
    {
        return new Regex("^[a-z]+$").matches(code)
    }
}
''', [], {}),
    ('neg_already_hoisted', '''import scala.util.matching.Regex

class NegHoisted {
    private val cached = new Regex("^[A-Z]{3}$")

    def valid(code: String): Boolean = {
        return cached.matches(code)
    }
}
''', [], {}),
    ('neg_top_val', '''import scala.util.matching.Regex

private val topCached = new Regex("^[a-z]+$")

def useTopCached(code: String): Boolean = {
    return topCached.matches(code)
}
''', [], {}),
    ('neg_top_lambda', '''import scala.util.matching.Regex

val anonymous: () => Regex = () => new Regex("^[a-z]+$")
''', [], {}),
    ('neg_braced_import', '''import scala.util.matching.{Regex}

class NegBracedImport {
    def valid(code: String): Boolean = {
        return new Regex("^[a-z]+$").matches(code)
    }
}
''', [], {}),
    ('neg_interp_string', '''import scala.util.matching.Regex

class NegInterp {
    def valid(code: String, word: String): Boolean = {
        return new Regex(s"^$word[0-9]+").matches(code)
    }
}
''', [], {}),
    ('neg_braceless_loop', '''class NegBraceless {
    def build(items: List[String], prefixText: String): String = {
        val out = new StringBuilder()
        for (item <- items) do
            out.append(item)
        if (prefixText.nonEmpty) {
            out.append(prefixText.trim)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_loop_variable', '''class NegLoopVar {
    def join(prefixes: List[String]): String = {
        val out = new StringBuilder()
        for (prefix <- prefixes) {
            out.append(prefix.toLowerCase()).append(prefix)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_written_after_loop', '''class NegWrittenAfter {
    def join(items: List[String]): String = {
        var current = "a"
        val out = new StringBuilder()
        for (item <- items) {
            out.append(current.trim()).append(item)
        }
        current = "done"
        return out.toString()
    }
}
''', [], {}),
    ('neg_written_in_loop', '''class NegWrittenInside {
    def join(items: List[String]): String = {
        var current = "a"
        val out = new StringBuilder()
        for (item <- items) {
            out.append(current.toUpperCase()).append(item)
            current = item
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_compound_write', '''class NegCompound {
    def join(items: List[String]): String = {
        var current = "a"
        val out = new StringBuilder()
        for (item <- items) {
            out.append(current.trim()).append(item)
            current += item
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_passed_to_call', '''class NegPassed {
    def join(prefixText: String, items: List[String]): String = {
        println(prefixText)
        val out = new StringBuilder()
        for (item <- items) {
            out.append(prefixText.trim()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_receiver_elsewhere', '''class NegReceiver {
    def join(prefixText: String, items: List[String]): String = {
        val size = prefixText.hashCode()
        val out = new StringBuilder()
        for (item <- items) {
            out.append(prefixText.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_receiver_type_not_proved', '''class Meter(val level: Int) {
    def reading(): Int = level + 1
}

class NegMeter {
    def measure(meter: Meter, items: List[String]): Int = {
        var total = 0
        for (item <- items) {
            total += meter.reading()
        }
        return total
    }
}
''', [], {}),
    ('neg_qualified_receiver', '''class Box(val label: String)

class NegQualified {
    def join(box: Box, items: List[String]): String = {
        val out = new StringBuilder()
        var total = 0
        for (item <- items) {
            out.append(box.label.trim()).append(item)
            total += box.label.length
        }
        return out.toString() + total
    }
}
''', [], {}),
    ('neg_declared_after_loop', '''class NegLater {
    def build(items: List[String]): String = {
        val out = new StringBuilder()
        for (item <- items) {
            out.append(later.trim()).append(item)
        }
        return out.toString()
    }

    private val later: String = "x"
}
''', [], {}),
    ('neg_declared_inside_loop', '''class NegInner {
    def build(prefixText: String, items: List[String]): String = {
        val out = new StringBuilder()
        for (item <- items) {
            val local = prefixText + item
            out.append(local.trim()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_member_write', '''class Holder {
    var text: String = ""

    def toLowerCase(): String = text
}

class NegMemberWrite {
    def rewrite(holder: Holder, items: List[String]): String = {
        val out = new StringBuilder()
        for (item <- items) {
            holder.text = item
            out.append(holder.toLowerCase()).append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_empty_loop', '''class NegEmpty {
    def nothing(prefixText: String, items: List[String]): Unit = {
        for (item <- items) {
        }
    }
}
''', [], {}),
    ('neg_nested_comment', '''class NegComment {
    def nothing(prefixText: String, items: List[String]): String = {
        /* outer /* inner */ still comment Regex("x") */
        val out = new StringBuilder()
        for (item <- items) {
            out.append(item)
        }
        return out.toString()
    }
}
''', [], {}),
    ('neg_function_typed_val', '''class NegEta {
    def build(items: List[String], prefixText: String): Int = {
        var count = 0
        for (item <- items) {
            val f: () => String = prefixText.trim
            count += f().length
        }
        return count
    }
}
''', [], {}),
]


def unit(name, text):
    """Give a fixture its own package so equal top-level names never collide."""
    if re.match(r'^\s*package\s', text):
        return re.sub(r'^(\s*package\s+)\S+', r'\g<1>' + name, text, count=1)
    return 'package %s\n\n' % name + text


class Scala(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = scala.discover(src)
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
                    got = [(s.name, s.line, s.family, sorted(s.variants)) for s in scala.discover(text)]
                    self.assertEqual(got, [])

    def test_original_and_patched_fixtures_compile(self):
        tool = _scala_toolchain()
        if tool is None:
            self.skipTest('no Scala compiler in .toolchains')
        sources = {}
        for k, (name, src, want, patched) in enumerate(CASES):
            sources['Orig%d' % k] = unit('orig%d' % k, src)
            for variant, text in patched.items():
                key = 'Patch%d%s' % (k, variant.replace('_', ''))
                sources[key] = unit(key.lower(), text)
        exe, jdk = tool
        ok, output = compiles_with_scalac(exe, jdk, sources)
        self.assertTrue(ok, output)

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('object A { def f(): Unit = { val s = "open } }\n',
                    'object A { def f(): Unit = {\n',
                    'object A { def f(): Unit = { } } }\n',
                    'object A { /* open comment\n',
                    "object A { val c = 'ab' }\n"):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                scala.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
