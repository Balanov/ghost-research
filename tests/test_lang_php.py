"""PHP: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a PHP file body wrapped
in WRAP (one line: the opening tag), so a fixture line N is line N + 1 in the
scanned source. The compile test lints every fixture and every patched fixture
with the real php -l in one invocation, so a patch that only looks right fails.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import php
from support import toolchains

WRAP = '<?php\n'


def unit(body):
    return WRAP + body


def lints_with_php(sources):
    exe = toolchains() / 'php' / 'php.exe'
    if not exe.is_file():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        files = []
        for name, text in sources.items():
            path = base / (name + '.php')
            path.write_text(text, encoding='utf8', newline='')
            files.append(str(path))
        try:
            r = subprocess.run([str(exe), '-l', *files], capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


CASES = [
    ('construct_zone', '''function utcZone(): DateTimeZone
{
    return new DateTimeZone('UTC');
}
''', [('utcZone', 4, 'construct', ['object_all'])], {'object_all': '''function utcZone(): DateTimeZone
{
    static $_ghost_obj_4_12 = new DateTimeZone('UTC');
    return $_ghost_obj_4_12;
}
'''}),
    ('construct_double_quoted', '''function parisZone(): DateTimeZone
{
    $zone = new DateTimeZone("Europe/Paris");
    return $zone;
}
''', [('parisZone', 4, 'construct', ['object_all'])], {'object_all': '''function parisZone(): DateTimeZone
{
    static $_ghost_obj_4_13 = new DateTimeZone("Europe/Paris");
    $zone = $_ghost_obj_4_13;
    return $zone;
}
'''}),
    ('construct_method', '''class Clock
{
    public function zone(): DateTimeZone
    {
        return new DateTimeZone('UTC');
    }
}
''', [('zone', 6, 'construct', ['object_all'])], {'object_all': '''class Clock
{
    public function zone(): DateTimeZone
    {
        static $_ghost_obj_6_16 = new DateTimeZone('UTC');
        return $_ghost_obj_6_16;
    }
}
'''}),
    ('construct_two_calls', '''function pair(): array
{
    $a = new DateTimeZone('UTC');
    $b = new DateTimeZone('Europe/Paris');
    return [$a, $b];
}
''', [('pair', 4, 'construct', ['object_4_10', 'object_5_10', 'object_all'])], {
        'object_all': '''function pair(): array
{
    static $_ghost_obj_4_10 = new DateTimeZone('UTC');
    static $_ghost_obj_5_10 = new DateTimeZone('Europe/Paris');
    $a = $_ghost_obj_4_10;
    $b = $_ghost_obj_5_10;
    return [$a, $b];
}
''',
        'object_4_10': '''function pair(): array
{
    static $_ghost_obj_4_10 = new DateTimeZone('UTC');
    static $_ghost_obj_5_10 = new DateTimeZone('Europe/Paris');
    $a = $_ghost_obj_4_10;
    $b = new DateTimeZone('Europe/Paris');
    return [$a, $b];
}
''',
        'object_5_10': '''function pair(): array
{
    static $_ghost_obj_4_10 = new DateTimeZone('UTC');
    static $_ghost_obj_5_10 = new DateTimeZone('Europe/Paris');
    $a = new DateTimeZone('UTC');
    $b = $_ghost_obj_5_10;
    return [$a, $b];
}
'''}),
    ('construct_closure', '''function makeFactory(): Closure
{
    return function (): DateTimeZone {
        return new DateTimeZone('UTC');
    };
}
''', [('anonymous', 5, 'construct', ['object_all'])], {'object_all': '''function makeFactory(): Closure
{
    return function (): DateTimeZone {
        static $_ghost_obj_5_16 = new DateTimeZone('UTC');
        return $_ghost_obj_5_16;
    };
}
'''}),
    ('construct_static_decl', '''function cachedZone(): DateTimeZone
{
    static $zone = new DateTimeZone('UTC');
    return $zone;
}
''', [('cachedZone', 4, 'construct', ['object_all'])], {'object_all': '''function cachedZone(): DateTimeZone
{
    static $_ghost_obj_4_20 = new DateTimeZone('UTC');
    static $zone = $_ghost_obj_4_20;
    return $zone;
}
'''}),
    ('construct_namespaced_global_import', '''namespace App;

use DateTimeZone;

function zone(): DateTimeZone
{
    return new DateTimeZone('UTC');
}
''', [('zone', 8, 'construct', ['object_all'])], {'object_all': '''namespace App;

use DateTimeZone;

function zone(): DateTimeZone
{
    static $_ghost_obj_8_12 = new DateTimeZone('UTC');
    return $_ghost_obj_8_12;
}
'''}),
    ('inv_foreach_trim', '''function joinItems(array $items, string $prefix): string
{
    $out = '';
    foreach ($items as $item) {
        $out .= trim($prefix) . $item;
    }
    return $out;
}
''', [('joinItems', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''function joinItems(array $items, string $prefix): string
{
    $out = '';
    $_ghost_invariant_5 = trim($prefix);
    foreach ($items as $item) {
        $out .= _ghost_invariant_5 . $item;
    }
    return $out;
}
'''}),
    ('inv_for_strlen', '''function repeatCount(string $text, array $items): int
{
    $n = 0;
    for ($i = 0; $i < 3; $i++) {
        $n += strlen($text);
    }
    return $n;
}
''', [('repeatCount', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''function repeatCount(string $text, array $items): int
{
    $n = 0;
    $_ghost_invariant_5 = strlen($text);
    for ($i = 0; $i < 3; $i++) {
        $n += _ghost_invariant_5;
    }
    return $n;
}
'''}),
    ('inv_max_two_args', '''function widest(int $a, int $b, array $rows): int
{
    $best = 0;
    while (count($rows) > 0) {
        $best = max($a, $b);
        break;
    }
    return $best;
}
''', [('widest', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''function widest(int $a, int $b, array $rows): int
{
    $best = 0;
    $_ghost_invariant_5 = max($a, $b);
    while (count($rows) > 0) {
        $best = _ghost_invariant_5;
        break;
    }
    return $best;
}
'''}),
    ('inv_literal_arg', '''function rounded(string $label): float
{
    $sum = 0.0;
    foreach ([1, 2, 3] as $part) {
        $sum += round(1.5);
        $sum += strlen($label) * 0;
    }
    return $sum;
}
''', [('rounded', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''function rounded(string $label): float
{
    $sum = 0.0;
    $_ghost_invariant_5 = round(1.5);
    foreach ([1, 2, 3] as $part) {
        $sum += _ghost_invariant_5;
        $sum += strlen($label) * 0;
    }
    return $sum;
}
'''}),
    ('inv_method_while', '''class Greeter
{
    public function shout(string $name, array $names): string
    {
        $out = '';
        while ($names) {
            $out .= strtolower($name);
            array_pop($names);
        }
        return $out;
    }
}
''', [('shout', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''class Greeter
{
    public function shout(string $name, array $names): string
    {
        $out = '';
        $_ghost_invariant_7 = strtolower($name);
        while ($names) {
            $out .= _ghost_invariant_7;
            array_pop($names);
        }
        return $out;
    }
}
'''}),
    ('inv_do_while', '''function lowerAll(string $prefix, int $n): string
{
    $out = '';
    do {
        $out .= strtoupper($prefix);
        $n--;
    } while ($n > 0);
    return $out;
}
''', [('lowerAll', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''function lowerAll(string $prefix, int $n): string
{
    $out = '';
    $_ghost_invariant_5 = strtoupper($prefix);
    do {
        $out .= _ghost_invariant_5;
        $n--;
    } while ($n > 0);
    return $out;
}
'''}),
    ('neg_dynamic', '''function zoneFor(string $name): DateTimeZone
{
    return new DateTimeZone($name);
}
''', [], {}),
    ('neg_concat', '''function utcAlias(): DateTimeZone
{
    return new DateTimeZone('U' . 'TC');
}
''', [], {}),
    ('neg_interpolated_zone', '''function zoneWith(string $suffix): DateTimeZone
{
    return new DateTimeZone("Etc/$suffix");
}
''', [], {}),
    ('neg_top_level', '''$defaultZone = new DateTimeZone('UTC');

function useDefault(): DateTimeZone
{
    global $defaultZone;
    return $defaultZone;
}
''', [], {}),
    ('neg_namespaced_no_import', '''namespace App;

function zone(): DateTimeZone
{
    return new DateTimeZone('UTC');
}
''', [], {}),
    ('neg_imported_other_zone', r'''namespace App;

use Lib\DateTimeZone;

function zone(): DateTimeZone
{
    return new DateTimeZone('UTC');
}
''', [], {}),
    ('neg_own_zone_class', '''namespace App;

class DateTimeZone
{
    public function __construct(public string $name)
    {
    }
}

function zone(): DateTimeZone
{
    return new DateTimeZone('UTC');
}
''', [], {}),
    ('neg_already_hoisted', '''function zone(): DateTimeZone
{
    static $_ghost_obj_2_12 = new DateTimeZone('UTC');
    return $_ghost_obj_2_12;
}
''', [], {}),
    ('neg_interpolated_invariant', '''function measure(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen("$prefix");
    }
    return $n;
}
''', [], {}),
    ('neg_concat_assign', '''function appendCount(string $text, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($text);
        $text .= $item;
    }
    return $n;
}
''', [], {}),
    ('neg_loop_var', '''function itemLengths(array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($item);
    }
    return $n;
}
''', [], {}),
    ('neg_passed_to_call', '''function prefixLength(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($prefix);
        normalize($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_reference', '''function aliasPrefix(string $prefix, array $items): int
{
    $alias = &$prefix;
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_local_definition', '''namespace App;

function strlen(string $s): int
{
    return 0;
}

function prefixLength(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_use_function_alias', r'''namespace App;

use function Other\strlen;

function prefixLength(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_two_arg_trim', '''function trimmed(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen(trim($prefix, ' '));
    }
    return $n;
}
''', [], {}),
    ('neg_complex_arg', '''function dotted(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += strlen($prefix . $item);
    }
    return $n;
}
''', [], {}),
    ('neg_fully_qualified', '''function prefixLength(string $prefix, array $items): int
{
    $n = 0;
    foreach ($items as $item) {
        $n += \\strlen($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_outside_loop', '''function len(string $text): int
{
    return strlen($text);
}
''', [], {}),
    ('neg_empty_loop', '''function idle(string $prefix): int
{
    for ($i = 0; $i < 3; $i++) {
    }
    return 0;
}
''', [], {}),
    ('neg_closure_in_loop', '''function makers(array $items, string $prefix): array
{
    $out = [];
    foreach ($items as $item) {
        $out[] = function (int $x) use ($prefix) {
            return strlen($prefix) + $x;
        };
    }
    return $out;
}
''', [], {}),
    ('neg_zone_in_nested_default', '''function outer(): Closure
{
    $factory = function (DateTimeZone $tz = new DateTimeZone('UTC')): DateTimeZone {
        return $tz;
    };
    return $factory;
}
''', [], {}),
    ('neg_reused_foreach', '''function reuse(array $items, string $prefix): int
{
    $n = 0;
    foreach ($items as $prefix) {
        $n += strlen($prefix);
    }
    return $n;
}
''', [], {}),
    ('neg_reused_catch', '''function caught(array $items, Exception $error): int
{
    $n = 0;
    foreach ($items as $item) {
        try {
            $n += strlen($error);
            throw new Exception();
        } catch (Exception $error) {
            $n++;
        }
    }
    return $n;
}
''', [], {}),
]


class PHP(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, body, want, patched in CASES:
            with self.subTest(name):
                sites = php.discover(unit(body))
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], unit(text))

    def test_original_and_patched_fixtures_lint(self):
        sources = {}
        for k, (name, body, _, patched) in enumerate(CASES):
            sources['f%d_%s' % (k, name)] = unit(body)
            for variant, text in patched.items():
                sources['f%d_%s_%s' % (k, name, variant)] = unit(text)
        result = lints_with_php(sources)
        if result is None:
            self.skipTest('no PHP in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_construct_patches_report_nothing_again(self):
        for name, body, _, patched in CASES:
            if 'object_all' in patched:
                with self.subTest(name):
                    self.assertEqual(php.discover(unit(patched['object_all'])), [])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('<?php\nfunction f() {\n    $s = "open;\n}\n',
                    "<?php\nfunction f() {\n    $s = 'open;\n}\n",
                    '<?php\n/* open\nfunction f() {}\n',
                    '<?php\nfunction f() {\n    echo 1;\n',
                    '<?php\nfunction f() {}\n}\n',
                    '<?php\nfunction f() { echo (1 + 2; }\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                php.discover(src)

    def test_unsupported_literals_raise_lex_error(self):
        for src in ('<?php\nfunction f() {\n    $s = <<<EOT\nhello\nEOT;\n    return $s;\n}\n',
                    "<?php\nfunction f() {\n    $s = <<<'EOT'\nhello\nEOT;\n    return $s;\n}\n",
                    '<?php\nfunction f($name) {\n    return ${$name};\n}\n',
                    '<?php\nfunction f($name) {\n    return $$name;\n}\n',
                    '<?php\nfunction f() {\n    return `echo hi`;\n}\n'):
            with self.subTest(src=src), self.assertRaises(LexError):
                php.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
