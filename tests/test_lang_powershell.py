"""PowerShell: what the scanner must find, patch and leave alone.

Every expectation is written by hand. The compile test parses every fixture and
every patched fixture with the real PowerShell parser in one invocation, so a
patch that only looks right fails.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import powershell

CASES = [
    ('regex_new', '''function New-Matcher {
    return [regex]::new('^[a-z]+$')
}
''', [('New-Matcher', 2, 'regex', ['pattern_all'])], {'pattern_all': '''function New-Matcher {
    if ($null -eq $script:_ghost_rx_2_12) { $script:_ghost_rx_2_12 = [regex]::new('^[a-z]+$') }
    return $_ghost_rx_2_12
}
'''}),
    ('regex_match', '''function First-Digit($text) {
    return [regex]::Match($text, "[0-9]+$").Value
}
''', [('First-Digit', 2, 'regex', ['pattern_all'])], {'pattern_all': '''function First-Digit($text) {
    if ($null -eq $script:_ghost_rx_2_12) { $script:_ghost_rx_2_12 = [regex]::new("[0-9]+$") }
    return $_ghost_rx_2_12.Match($text).Value
}
'''}),
    ('regex_ismatch_param', '''function Test-Code {
    param([string]$Code)
    return [regex]::IsMatch($Code, '^[A-Z]{3}$')
}
''', [('Test-Code', 3, 'regex', ['pattern_all'])], {'pattern_all': '''function Test-Code {
    param([string]$Code)
    if ($null -eq $script:_ghost_rx_3_12) { $script:_ghost_rx_3_12 = [regex]::new('^[A-Z]{3}$') }
    return $_ghost_rx_3_12.IsMatch($Code)
}
'''}),
    ('regex_replace', '''function Remove-Digits([string]$text) {
    return [regex]::Replace($text, '\\d+', '')
}
''', [('Remove-Digits', 2, 'regex', ['pattern_all'])], {'pattern_all': '''function Remove-Digits([string]$text) {
    if ($null -eq $script:_ghost_rx_2_12) { $script:_ghost_rx_2_12 = [regex]::new('\\d+') }
    return $_ghost_rx_2_12.Replace($text, '')
}
'''}),
    ('regex_split', '''function Split-Fields([string]$line) {
    return [regex]::Split($line, "\\s*,\\s*")
}
''', [('Split-Fields', 2, 'regex', ['pattern_all'])], {'pattern_all': '''function Split-Fields([string]$line) {
    if ($null -eq $script:_ghost_rx_2_12) { $script:_ghost_rx_2_12 = [regex]::new("\\s*,\\s*") }
    return $_ghost_rx_2_12.Split($line)
}
'''}),
    ('regex_multicalls', '''function Check-Both($text) {
    $a = [regex]::IsMatch($text, 'alpha')
    $b = [regex]::Match($text, 'beta')
    return $a -and $b
}
''', [('Check-Both', 2, 'regex', ['pattern_2_10', 'pattern_3_10', 'pattern_all'])], {
        'pattern_all': '''function Check-Both($text) {
    if ($null -eq $script:_ghost_rx_2_10) { $script:_ghost_rx_2_10 = [regex]::new('alpha') }
    if ($null -eq $script:_ghost_rx_3_10) { $script:_ghost_rx_3_10 = [regex]::new('beta') }
    $a = $_ghost_rx_2_10.IsMatch($text)
    $b = $_ghost_rx_3_10.Match($text)
    return $a -and $b
}
''',
        'pattern_2_10': '''function Check-Both($text) {
    if ($null -eq $script:_ghost_rx_2_10) { $script:_ghost_rx_2_10 = [regex]::new('alpha') }
    $a = $_ghost_rx_2_10.IsMatch($text)
    $b = [regex]::Match($text, 'beta')
    return $a -and $b
}
''',
        'pattern_3_10': '''function Check-Both($text) {
    if ($null -eq $script:_ghost_rx_3_10) { $script:_ghost_rx_3_10 = [regex]::new('beta') }
    $a = [regex]::IsMatch($text, 'alpha')
    $b = $_ghost_rx_3_10.Match($text)
    return $a -and $b
}
''',
    }),
    ('regex_advanced_param', '''function Test-Pattern {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string] $Code
    )
    return [regex]::IsMatch($Code, "^[a-z]+$")
}
''', [('Test-Pattern', 7, 'regex', ['pattern_all'])], {'pattern_all': '''function Test-Pattern {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string] $Code
    )
    if ($null -eq $script:_ghost_rx_7_12) { $script:_ghost_rx_7_12 = [regex]::new("^[a-z]+$") }
    return $_ghost_rx_7_12.IsMatch($Code)
}
'''}),
    ('regex_class_method', '''class Validator {
    [string] Normalize([string] $text) {
        return [regex]::Replace($text, '[^a-z]', '')
    }
}
''', [('Normalize', 3, 'regex', ['pattern_all'])], {'pattern_all': '''class Validator {
    [string] Normalize([string] $text) {
        if ($null -eq $script:_ghost_rx_3_16) { $script:_ghost_rx_3_16 = [regex]::new('[^a-z]') }
        return $script:_ghost_rx_3_16.Replace($text, '')
    }
}
'''}),
    ('regex_backtick_quote', '''function Test-Escaped($text) {
    return [regex]::IsMatch($text, "a`"b$")
}
''', [('Test-Escaped', 2, 'regex', ['pattern_all'])], {'pattern_all': '''function Test-Escaped($text) {
    if ($null -eq $script:_ghost_rx_2_12) { $script:_ghost_rx_2_12 = [regex]::new("a`"b$") }
    return $_ghost_rx_2_12.IsMatch($text)
}
'''}),
    ('regex_after_interpolated', '''function Show-Date {
    $stamp = "now: $(Get-Date -Format 'HH:mm') ${env:USERNAME}"
    return [regex]::IsMatch($stamp, '\\d+')
}
''', [('Show-Date', 3, 'regex', ['pattern_all'])], {'pattern_all': '''function Show-Date {
    if ($null -eq $script:_ghost_rx_3_12) { $script:_ghost_rx_3_12 = [regex]::new('\\d+') }
    $stamp = "now: $(Get-Date -Format 'HH:mm') ${env:USERNAME}"
    return $_ghost_rx_3_12.IsMatch($stamp)
}
'''}),
    ('invariant_tolower', '''function Join-Lower($prefix, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
    }
    return $out
}
''', [('Join-Lower', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Join-Lower($prefix, $items) {
    $out = ''
    $_ghost_invariant_3 = $prefix.ToLower()
    foreach ($item in $items) {
        $out = $out + $_ghost_invariant_3 + $item
    }
    return $out
}
'''}),
    ('invariant_toupper_param', '''function Join-Upper {
    param([string]$prefix, $items)
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToUpper() + $item
    }
    return $out
}
''', [('Join-Upper', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''function Join-Upper {
    param([string]$prefix, $items)
    $out = ''
    $_ghost_invariant_4 = $prefix.ToUpper()
    foreach ($item in $items) {
        $out = $out + $_ghost_invariant_4 + $item
    }
    return $out
}
'''}),
    ('invariant_trim_cmdlet', '''function Trim-All {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$prefix,
        $items
    )
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.Trim() + $item
    }
    return $out
}
''', [('Trim-All', 9, 'invariant', ['invariant_9'])], {'invariant_9': '''function Trim-All {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$prefix,
        $items
    )
    $out = ''
    $_ghost_invariant_9 = $prefix.Trim()
    foreach ($item in $items) {
        $out = $out + $_ghost_invariant_9 + $item
    }
    return $out
}
'''}),
    ('invariant_tostring', '''function Format-Numbers($n, $items) {
    $out = ''
    for ($i = 0; $i -lt 3; $i++) {
        $out = $out + $n.ToString() + $items[$i]
    }
    return $out
}
''', [('Format-Numbers', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Format-Numbers($n, $items) {
    $out = ''
    $_ghost_invariant_3 = $n.ToString()
    for ($i = 0; $i -lt 3; $i++) {
        $out = $out + $_ghost_invariant_3 + $items[$i]
    }
    return $out
}
'''}),
    ('invariant_int_parse', '''function Read-Number($text, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [int]::Parse($text)
    }
    return $n
}
''', [('Read-Number', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Read-Number($text, $items) {
    $n = 0
    $_ghost_invariant_3 = [int]::Parse($text)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_double_parse', '''function Read-Double($text, $items) {
    $n = 0.0
    for ($i = 0; $i -lt 3; $i++) {
        $n = [double]::Parse($text)
    }
    return $n
}
''', [('Read-Double', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Read-Double($text, $items) {
    $n = 0.0
    $_ghost_invariant_3 = [double]::Parse($text)
    for ($i = 0; $i -lt 3; $i++) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_abs', '''function Abs-All($value, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Abs($value)
    }
    return $n
}
''', [('Abs-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Abs-All($value, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Abs($value)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_floor', '''function Floor-All($value, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Floor($value)
    }
    return $n
}
''', [('Floor-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Floor-All($value, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Floor($value)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_ceiling', '''function Ceiling-All($value, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Ceiling($value)
    }
    return $n
}
''', [('Ceiling-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Ceiling-All($value, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Ceiling($value)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_round', '''function Round-All($value, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Round($value, 2)
    }
    return $n
}
''', [('Round-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Round-All($value, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Round($value, 2)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_max', '''function Max-All($a, $b, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Max($a, $b)
    }
    return $n
}
''', [('Max-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Max-All($a, $b, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Max($a, $b)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_math_min', '''function Min-All($a, $b, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Min($a, $b)
    }
    return $n
}
''', [('Min-All', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Min-All($a, $b, $items) {
    $n = 0
    $_ghost_invariant_3 = [math]::Min($a, $b)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_case_insensitive_parse', '''function Parse-Case($text, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [Int]::parse($text)
    }
    return $n
}
''', [('Parse-Case', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Parse-Case($text, $items) {
    $n = 0
    $_ghost_invariant_3 = [Int]::parse($text)
    foreach ($item in $items) {
        $n = $_ghost_invariant_3
    }
    return $n
}
'''}),
    ('invariant_case_insensitive_trim', '''function Case-Trim($text, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $text.trim() + $item
    }
    return $out
}
''', [('Case-Trim', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function Case-Trim($text, $items) {
    $out = ''
    $_ghost_invariant_3 = $text.trim()
    foreach ($item in $items) {
        $out = $out + $_ghost_invariant_3 + $item
    }
    return $out
}
'''}),
    # Negative fixtures.
    ('neg_dynamic_regex', '''function Test-Dynamic($text, $pattern) {
    return [regex]::IsMatch($text, $pattern)
}
''', [], {}),
    ('neg_interpolated_regex', '''function Test-Interp($text, $part) {
    return [regex]::IsMatch($text, "^$part$")
}
''', [], {}),
    ('neg_concatenated_regex', '''function Test-Concat($text, $part) {
    return [regex]::IsMatch($text, '^' + $part)
}
''', [], {}),
    ('neg_regex_extra_arg', '''function Test-Extra($text) {
    return [regex]::IsMatch($text, 'x', 'IgnoreCase')
}
''', [], {}),
    ('neg_regex_new_two_args', '''function Test-New() {
    return [regex]::new('x', 0)
}
''', [], {}),
    ('neg_regex_new_dynamic', '''function New-Dynamic($pattern) {
    return [regex]::new($pattern)
}
''', [], {}),
    ('neg_regex_outside_function', '''$cached = [regex]::new('x')
function Use-Cached($text) {
    return $cached.IsMatch($text)
}
''', [], {}),
    ('neg_construct_nested_function', '''function Outer($text) {
    function Inner($t) {
        return [regex]::IsMatch($t, 'x')
    }
    return Inner $text
}
''', [], {}),
    ('neg_construct_scriptblock_top', '''$sb = { [regex]::IsMatch($args[0], 'x') }
''', [], {}),
    ('regex_advanced_blocks', '''function Process-Text {
    [CmdletBinding()]
    param([string]$text)
    begin {
        $cache = [regex]::new('x')
    }
    process {
        return $text
    }
}
''', [('Process-Text', 5, 'regex', ['pattern_all'])], {'pattern_all': '''function Process-Text {
    [CmdletBinding()]
    param([string]$text)
    begin {
        if ($null -eq $script:_ghost_rx_5_18) { $script:_ghost_rx_5_18 = [regex]::new('x') }
        $cache = $_ghost_rx_5_18
    }
    process {
        return $text
    }
}
'''}),
    ('neg_written_in_loop', '''function Written-In($prefix, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
        $prefix = $item
    }
    return $out
}
''', [], {}),
    ('neg_written_after_loop', '''function Written-After($prefix, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
    }
    $prefix = 'done'
    return $out
}
''', [], {}),
    ('neg_loop_variable', '''function Loop-Var($prefixes) {
    $out = ''
    foreach ($prefix in $prefixes) {
        $out = $out + $prefix.ToLower()
    }
    return $out
}
''', [], {}),
    ('neg_foreach_shadows_param', '''function Shadow-Item($item, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $item.ToLower()
    }
    return $out
}
''', [], {}),
    ('neg_passed_to_call', '''function Passed-Call($prefix, $items) {
    Write-Verbose ($prefix)
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
    }
    return $out
}
''', [], {}),
    ('neg_receiver_elsewhere', '''function Receiver-Elsewhere($prefix, $items) {
    $upper = $prefix.ToUpper()
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
    }
    return $out
}
''', [], {}),
    ('neg_property_chain_receiver', '''function Chain-Receiver($box, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $box.Prefix.ToLower() + $item
    }
    return $out
}
''', [], {}),
    ('neg_indexed_receiver', '''function Indexed-Receiver($prefixes, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefixes[0].ToLower()
    }
    return $out
}
''', [], {}),
    ('neg_method_with_argument', '''function Trim-Arg($prefix, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $prefix.Trim('x') + $item
    }
    return $out
}
''', [], {}),
    ('neg_literal_receiver', '''function Literal-Receiver($items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + 'ABC'.ToLower()
    }
    return $out
}
''', [], {}),
    ('neg_class_shadows_math', '''class math {
    static [double] Max([double] $a, [double] $b) { return $a }
}

function Own-Math($a, $b, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Max($a, $b)
    }
    return $n
}
''', [], {}),
    ('neg_math_wrong_arity', '''function Wrong-Arity($a, $items) {
    $n = 0
    foreach ($item in $items) {
        $n = [math]::Max($a)
    }
    return $n
}
''', [], {}),
    ('neg_already_hoisted', '''function Already-Hoisted($prefix, $items) {
    $out = ''
    $_ghost_invariant_4 = $prefix.ToLower()
    foreach ($item in $items) {
        $out = $out + $prefix.ToLower() + $item
    }
    return $out
}
''', [], {}),
    ('neg_multi_assign', '''function Swap-Lower($a, $b, $items) {
    $out = ''
    foreach ($item in $items) {
        $out = $out + $a.ToLower()
        $a, $b = $b, $a
    }
    return $out
}
''', [], {}),
    ('neg_do_while_trailing', '''function Do-Lower($prefix) {
    do {
        $x = 1
    }
    while ($false)
    if ($true) {
        $y = $prefix.ToLower()
    }
    return $y
}
''', [], {}),
    ('neg_interpolated_pure_arg', '''function Interp-Parse($n, $items) {
    $total = 0
    foreach ($item in $items) {
        $total = [int]::Parse("$n")
    }
    return $total
}
''', [], {}),
    ('neg_empty_loop', '''function Empty-Loop($prefix, $items) {
    foreach ($item in $items) {
    }
    return $prefix
}
''', [], {}),
]


PARSER = (
    "& { param($dir) $bad = 0; "
    "foreach ($f in (Get-ChildItem -LiteralPath $dir -Filter '*.ps1' | Sort-Object Name)) { "
    "$t = $null; $e = $null; "
    "[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$t, [ref]$e) | Out-Null; "
    "foreach ($er in $e) { Write-Output ($f.Name + ':' + $er.Extent.StartLineNumber + ': ' + $er.Message); $bad = 1 } }; "
    "exit $bad }"
)


def parses_with_powershell(sources):
    """sources: {file name: PowerShell source}. None when powershell.exe is missing."""
    exe = shutil.which('powershell.exe') or shutil.which('powershell')
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / (name + '.ps1')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([exe, '-NoProfile', '-NonInteractive', '-Command', PARSER, str(base)],
                               capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


class PowerShell(unittest.TestCase):
    def test_module_shape(self):
        self.assertEqual(powershell.LANGUAGE, 'powershell')
        self.assertEqual(powershell.NAME, 'PowerShell')
        self.assertEqual(powershell.EXTENSIONS, ('.ps1', '.psm1'))
        self.assertEqual(powershell.FAMILIES, ('regex', 'invariant'))

    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = powershell.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_patched_constructs_report_nothing_again(self):
        for name, src, want, patched in CASES:
            if not any(family == 'regex' for _, _, family, _ in want):
                continue
            for variant, text in patched.items():
                if variant != 'pattern_all':
                    continue
                with self.subTest(name):
                    self.assertEqual(powershell.discover(text), [])
            if len(want) == 1 and want[0][2] == 'regex' and len(want[0][3]) == 1:
                for variant, text in patched.items():
                    with self.subTest(name=name + ':' + variant):
                        self.assertEqual(powershell.discover(text), [])

    def test_original_and_patched_fixtures_parse(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['F%d' % k] = src
            for variant, text in patched.items():
                sources['F%d_%s' % (k, variant)] = text
        result = parses_with_powershell(sources)
        if result is None:
            self.skipTest('no powershell.exe on PATH')
        self.assertTrue(result[0], result[1])

    def test_ps7_unicode_escape_braces_lex(self):
        braced = '''function Get-Code([string]$Text) {
    ${na`u{2195}me} = $Text
    return [regex]::IsMatch($Text, '^a+$')
}
'''
        sites = powershell.discover(braced)
        self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                         [('Get-Code', 3, 'regex', ['pattern_all'])])
        bare = '''function Get-Name {
    $name = 'x'
    return xyzzy`u{2195} $name
}
'''
        self.assertEqual(powershell.discover(bare), [])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('function f { $s = "open }\n',
                    'function f {\n    <# open comment\n}\n',
                    "function f {\n    $s = @'\nopen\n}\n",
                    'function f {\n',
                    'function f { } }\n',
                    "function f { return [regex]::new('x' }\n"):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                powershell.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
