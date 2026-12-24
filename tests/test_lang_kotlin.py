"""Kotlin: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a complete source file
scanned as written, so a fixture line N is line N of the scanned source.
The compile test builds every fixture and every patched fixture as a real
Kotlin source in ONE kotlinc invocation, so a patch that only looks right fails.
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
from ghostscan.langs import kotlin


def _toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent / '.toolchains'))


def _kotlin_toolchain():
    tc = _toolchains()
    exes = sorted(tc.glob('kotlin*/kotlinc/bin/kotlinc.bat'))
    jdks = sorted(tc.glob('jdk21/jdk-*'))
    if not exes or not jdks:
        return None
    return exes[0], jdks[0]


def compiles_with_kotlinc(exe, jdk, sources):
    """sources: {file base name: Kotlin source}. None when the compiler is missing."""
    env = dict(os.environ, JAVA_HOME=str(jdk))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / (name + '.kt')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([str(exe), '-nowarn', '-d', str(base / 'out'),
                                *sorted(n + '.kt' for n in sources)],
                               cwd=str(base), env=env, capture_output=True, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('regex_member', '''class RegexMember {
    fun valid(code: String): Boolean {
        return Regex("^[A-Z]{3}$").matches(code)
    }
}
''', [('valid', 3, 'regex', ['regex_all'])], {'regex_all': '''class RegexMember {
private val _ghost_rx_3_16 = Regex("^[A-Z]{3}$")

    fun valid(code: String): Boolean {
        return _ghost_rx_3_16.matches(code)
    }
}
'''}),
    ('regex_top_level', '''fun topRegex(code: String): Boolean {
    return Regex("^[a-z]+$").matches(code)
}
''', [('topRegex', 2, 'regex', ['regex_all'])], {'regex_all': '''private val _ghost_rx_2_12 = Regex("^[a-z]+$")

fun topRegex(code: String): Boolean {
    return _ghost_rx_2_12.matches(code)
}
'''}),
    ('regex_top_level_packaged', '''package demo

import kotlin.text.Regex

fun packagedRegex(code: String): Boolean {
    return Regex("^[a-z]+$").matches(code)
}
''', [('packagedRegex', 6, 'regex', ['regex_all'])], {'regex_all': '''package demo

import kotlin.text.Regex

private val _ghost_rx_6_12 = Regex("^[a-z]+$")

fun packagedRegex(code: String): Boolean {
    return _ghost_rx_6_12.matches(code)
}
'''}),
    ('regex_interface', '''interface Shape {
    fun isCode(s: String): Boolean {
        return Regex("^[a-z]+$").matches(s)
    }
}
''', [('isCode', 3, 'regex', ['regex_all'])], {'regex_all': '''private val _ghost_rx_3_16 = Regex("^[a-z]+$")

interface Shape {
    fun isCode(s: String): Boolean {
        return _ghost_rx_3_16.matches(s)
    }
}
'''}),
    ('regex_local', '''fun outerLocal(code: String): Boolean {
    fun inner(code: String): Boolean {
        return Regex("^[A-Z]{3}$").matches(code)
    }
    return inner(code)
}
''', [('inner', 3, 'regex', ['regex_all'])], {'regex_all': '''fun outerLocal(code: String): Boolean {
val _ghost_rx_3_16 = Regex("^[A-Z]{3}$")

    fun inner(code: String): Boolean {
        return _ghost_rx_3_16.matches(code)
    }
    return inner(code)
}
'''}),
    ('regex_raw_string', '''class RawRegex {
    fun digits(text: String): Boolean {
        return Regex("""[0-9]+""").matches(text)
    }
}
''', [('digits', 3, 'regex', ['regex_all'])], {'regex_all': '''class RawRegex {
private val _ghost_rx_3_16 = Regex("""[0-9]+""")

    fun digits(text: String): Boolean {
        return _ghost_rx_3_16.matches(text)
    }
}
'''}),
    ('regex_backtick_member', '''class BacktickSample {
    fun `spaced name and it's fine`(code: String): Boolean {
        return Regex("^[a-z]+$").matches(code)
    }
}
''', [("`spaced name and it's fine`", 3, 'regex', ['regex_all'])], {'regex_all': '''class BacktickSample {
private val _ghost_rx_3_16 = Regex("^[a-z]+$")

    fun `spaced name and it's fine`(code: String): Boolean {
        return _ghost_rx_3_16.matches(code)
    }
}
'''}),
    ('invariant_lowercase', '''fun lowerJoin(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.lowercase()).append(item)
    }
    return out.toString()
}
''', [('lowerJoin', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun lowerJoin(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.lowercase();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_uppercase', '''fun upperJoin(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.uppercase()).append(item)
    }
    return out.toString()
}
''', [('upperJoin', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun upperJoin(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.uppercase();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_trim_member', '''class InvTrim {
    fun trimJoin(prefix: String, items: List<String>): String {
        val out = StringBuilder()
        for (item in items) {
            out.append(prefix.trim()).append(item)
        }
        return out.toString()
    }
}
''', [('trimJoin', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''class InvTrim {
    fun trimJoin(prefix: String, items: List<String>): String {
        val out = StringBuilder()
        val _ghost_invariant_4 = prefix.trim();
        for (item in items) {
            out.append(_ghost_invariant_4).append(item)
        }
        return out.toString()
    }
}
'''}),
    ('invariant_trim_start_while', '''fun trimStartLoop(prefix: String, items: List<String>): String {
    var i = 0
    val out = StringBuilder()
    while (i < items.size) {
        out.append(prefix.trimStart()).append(items[i])
        i++
    }
    return out.toString()
}
''', [('trimStartLoop', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''fun trimStartLoop(prefix: String, items: List<String>): String {
    var i = 0
    val out = StringBuilder()
    val _ghost_invariant_4 = prefix.trimStart();
    while (i < items.size) {
        out.append(_ghost_invariant_4).append(items[i])
        i++
    }
    return out.toString()
}
'''}),
    ('invariant_trim_end', '''fun trimEndLoop(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.trimEnd()).append(item)
    }
    return out.toString()
}
''', [('trimEndLoop', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun trimEndLoop(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.trimEnd();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_to_string', '''fun labelLoop(n: Int, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(n.toString()).append(item)
    }
    return out.toString()
}
''', [('labelLoop', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun labelLoop(n: Int, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = n.toString();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_is_empty', '''fun emptyCheck(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.isEmpty()).append(item)
    }
    return out.toString()
}
''', [('emptyCheck', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun emptyCheck(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.isEmpty();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_is_not_empty', '''fun notEmptyCheck(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.isNotEmpty()).append(item)
    }
    return out.toString()
}
''', [('notEmptyCheck', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun notEmptyCheck(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.isNotEmpty();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('invariant_count', '''fun countLoop(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.count()).append(item)
    }
    return out.toString()
}
''', [('countLoop', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''fun countLoop(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    val _ghost_invariant_3 = prefix.count();
    for (item in items) {
        out.append(_ghost_invariant_3).append(item)
    }
    return out.toString()
}
'''}),
    ('neg_dynamic', '''fun dynamicRegex(code: String, pattern: String): Boolean {
    return Regex(pattern).matches(code)
}
''', [], {}),
    ('neg_regex_two_args', '''fun caseInsensitive(code: String): Boolean {
    return Regex("^[a-z]+$", RegexOption.IGNORE_CASE).matches(code)
}
''', [], {}),
    ('neg_regex_named_arg', '''fun namedPattern(code: String): Boolean {
    return Regex(pattern = "^[a-z]+$").matches(code)
}
''', [], {}),
    ('neg_regex_concat', '''fun dynamicConcat(tail: String, code: String): Boolean {
    return Regex("^" + tail).matches(code)
}
''', [], {}),
    ('neg_regex_expression_body', '''fun expressionRegex(code: String): Boolean = Regex("^[a-z]+$").matches(code)
''', [], {}),
    ('neg_regex_already_hoisted', '''class Cached {
    private val cached = Regex("^[A-Z]{3}$")

    fun valid(code: String): Boolean {
        return cached.matches(code)
    }
}
''', [], {}),
    ('neg_regex_top_field', '''private val topCached = Regex("^[a-z]+$")

fun useTopCached(code: String): Boolean {
    return topCached.matches(code)
}
''', [], {}),
    ('neg_lambda_outside_function', '''val anonymous = { Regex("^[a-z]+$") }
''', [], {}),
    ('neg_loop_variable', '''fun loopVariable(prefixes: List<String>): String {
    val out = StringBuilder()
    for (prefix in prefixes) {
        out.append(prefix.lowercase())
    }
    return out.toString()
}
''', [], {}),
    ('neg_written_after_loop', '''fun writtenLater(prefix: String, items: List<String>): String {
    var current = prefix
    val out = StringBuilder()
    for (item in items) {
        out.append(current.trim())
    }
    current = "done"
    return out.toString()
}
''', [], {}),
    ('neg_written_in_loop', '''fun writtenInside(prefix: String, items: List<String>): String {
    var current = prefix
    val out = StringBuilder()
    for (item in items) {
        out.append(current.uppercase())
        current = item
    }
    return out.toString()
}
''', [], {}),
    ('neg_compound_write', '''fun compoundWrite(prefix: String, items: List<String>): String {
    var current = prefix
    val out = StringBuilder()
    for (item in items) {
        out.append(current.trimStart())
        current += item
    }
    return out.toString()
}
''', [], {}),
    ('neg_passed_to_call', '''fun passedElsewhere(prefix: String, items: List<String>): String {
    println(prefix)
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.trim()).append(item)
    }
    return out.toString()
}
''', [], {}),
    ('neg_receiver_elsewhere', '''fun receiverElsewhere(prefix: String, items: List<String>): String {
    val size = prefix.hashCode()
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.lowercase()).append(item)
    }
    return out.toString()
}
''', [], {}),
    ('neg_receiver_type_not_proved', '''class Meter(val level: Int) {
    fun reading(): Int = level + 1
}

fun measure(meter: Meter, items: List<String>): Int {
    var total = 0
    for (item in items) {
        total += meter.reading()
    }
    return total
}
''', [], {}),
    ('neg_qualified_receiver', '''class Box(val label: String)

fun nestedReceiver(box: Box, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(box.label.trim()).append(item)
    }
    return out.toString()
}
''', [], {}),
    ('neg_declared_after_loop', '''class LateProperty {
    fun build(items: List<String>): String {
        val out = StringBuilder()
        for (item in items) {
            out.append(later.trim()).append(item)
        }
        return out.toString()
    }

    private val later: String = "x"
}
''', [], {}),
    ('neg_declared_inside_loop', '''fun declaredInside(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        val local = prefix + item
        out.append(local.trim())
    }
    return out.toString()
}
''', [], {}),
    ('neg_member_write', '''class Holder {
    var text: String = ""
}

fun memberWrite(holder: Holder, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        holder.text = item
        out.append(holder.toString())
    }
    return out.toString()
}
''', [], {}),
    ('neg_method_with_argument', '''fun withArgument(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(prefix.replace("a", "b")).append(item)
    }
    return out.toString()
}
''', [], {}),
    ('neg_non_pure_no_arg', '''class Counter {
    fun next(): Int = 1
}

fun countdown(counter: Counter, items: List<String>): Int {
    var total = 0
    for (item in items) {
        total += counter.next()
    }
    return total
}
''', [], {}),
    ('neg_file_defines_function', '''private fun normalize(text: String): String = text.trim()

fun ownFunction(prefix: String, items: List<String>): String {
    val out = StringBuilder()
    for (item in items) {
        out.append(normalize(prefix))
    }
    return out.toString()
}
''', [], {}),
    ('neg_empty_loop', '''fun emptyLoop(prefix: String, items: List<String>) {
    for (item in items) {
    }
}
''', [], {}),
    ('neg_nested_comments_only', '''fun commented(prefix: String, items: List<String>): String {
    /* outer /* inner */ still comment */
    val out = StringBuilder()
    for (item in items) {
        out.append(item)
    }
    return out.toString()
}
''', [], {}),
]


class Kotlin(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = kotlin.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_patched_sources_report_nothing_again(self):
        for name, src, want, patched in CASES:
            for variant, text in patched.items():
                with self.subTest(name=name, variant=variant):
                    sites = kotlin.discover(text)
                    got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                    self.assertEqual(got, [])

    def test_original_and_patched_fixtures_compile(self):
        tool = _kotlin_toolchain()
        if tool is None:
            self.skipTest('no Kotlin compiler in .toolchains')
        def unit(name, text):
            # Every fixture is a file of its own, in a package of its own.
            if text.lstrip().startswith('package '):
                return re.sub(r'^(\s*package\s+)\S+', r'\g<1>' + name, text, count=1)
            return 'package %s\n\n' % name + text

        sources = {}
        for k, (name, src, want, patched) in enumerate(CASES):
            sources['Orig%d' % k] = unit('orig%d' % k, src)
            for variant, text in patched.items():
                sources['Patch%d%s' % (k, variant.replace('_', ''))] = unit(
                    'patch%d%s' % (k, variant.replace('_', '')), text)
        exe, jdk = tool
        ok, output = compiles_with_kotlinc(exe, jdk, sources)
        self.assertTrue(ok, output)

    def test_module_shape(self):
        self.assertEqual(kotlin.LANGUAGE, 'kotlin')
        self.assertEqual(kotlin.EXTENSIONS, ('.kt',))
        self.assertEqual(kotlin.FAMILIES, ('regex', 'invariant'))
        self.assertTrue(kotlin.CONFIG.spec.char_literals)
        self.assertIn(('/*', '*/', True), kotlin.CONFIG.spec.block_comments)

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        bad = (
            'fun f() { val s = "open\n}\n',
            'fun f() { /* open\n',
            'fun f() { /* outer /* inner */ }\n',
            'fun f() { val s = """open }\n',
            "fun f() { val c = 'a\n}\n",
            'fun f() {\n',
            'fun f() { } }\n',
            'fun f() { g(1 }\n',
        )
        for src in bad:
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                kotlin.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
