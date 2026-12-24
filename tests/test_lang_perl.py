"""Perl: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is a Perl file body wrapped
in unit() (two lines: package and use strict), so a fixture line N is line N + 2
in the scanned source. The regex rule declares one file-scope my (top-level,
after the leading package/use headers); the invariant rule declares a my before
the loop, either at file scope or inside a named or anonymous sub. Perl has no
member declarations here: package subs are plain functions. The compile test
checks every fixture and every patched fixture with the real perl -c; every
fixture has its own package name and gets its own perl -c call inside one
helper call, because perl -c compiles one file per invocation.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import perl
from support import toolchains

HEAD = 'package %s;\nuse strict;\n'


def unit(body, pkg='Sample'):
    return HEAD % pkg + body


def compiles_with_perl(sources):
    """sources: {package name: Perl source}. Returns None when perl is missing."""
    exe = shutil.which('perl')
    if not exe:
        for cand in (toolchains() / 'perl' / 'perl.exe',
                     Path(r'C:\Program Files\Git\usr\bin\perl.exe'),
                     Path(r'C:\Program Files\Git\usr\bin\perl'),
                     Path(r'C:\Strawberry\perl\bin\perl.exe')):
            if cand.is_file():
                exe = str(cand)
                break
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        files = []
        for name, text in sorted(sources.items()):
            path = base / (name + '.pm')
            path.write_text(text, encoding='utf8', newline='')
            files.append(str(path))
        log = []
        ok = True
        for path in files:
            try:
                r = subprocess.run([exe, '-c', '-I', str(base), path],
                                   capture_output=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as exc:
                return False, str(exc)
            log.append((r.stdout + r.stderr).decode('utf8', 'replace'))
            if r.returncode != 0:
                ok = False
        return ok, '\n'.join(log)


# name, body, [(function, line, family, sorted variants)], {variant: patched body}
CASES = [
    ('regex_named', '''sub is_code {
    my ($code) = @_;
    return $code =~ qr/^[A-Z]{3}$/;
}
''', [('is_code', 5, 'regex', ['rx_all'])], {'rx_all': '''my $_ghost_rx_5_21 = qr/^[A-Z]{3}$/;

sub is_code {
    my ($code) = @_;
    return $code =~ $_ghost_rx_5_21;
}
'''}),
    ('regex_two', '''sub classify {
    my ($text) = @_;
    return 'num' if $text =~ qr/^[0-9]+$/;
    return 'word' if $text =~ qr/^[a-z]+$/;
    return 'other';
}
''', [('classify', 5, 'regex', ['rx_5_30', 'rx_6_31', 'rx_all'])], {
        'rx_all': '''my $_ghost_rx_5_30 = qr/^[0-9]+$/;

my $_ghost_rx_6_31 = qr/^[a-z]+$/;

sub classify {
    my ($text) = @_;
    return 'num' if $text =~ $_ghost_rx_5_30;
    return 'word' if $text =~ $_ghost_rx_6_31;
    return 'other';
}
''',
        'rx_5_30': '''my $_ghost_rx_5_30 = qr/^[0-9]+$/;

my $_ghost_rx_6_31 = qr/^[a-z]+$/;

sub classify {
    my ($text) = @_;
    return 'num' if $text =~ $_ghost_rx_5_30;
    return 'word' if $text =~ qr/^[a-z]+$/;
    return 'other';
}
''',
        'rx_6_31': '''my $_ghost_rx_5_30 = qr/^[0-9]+$/;

my $_ghost_rx_6_31 = qr/^[a-z]+$/;

sub classify {
    my ($text) = @_;
    return 'num' if $text =~ qr/^[0-9]+$/;
    return 'word' if $text =~ $_ghost_rx_6_31;
    return 'other';
}
'''}),
    ('regex_anonymous_sub', r'''my $checker = sub {
    my ($value) = @_;
    return $value =~ qr/^\d+$/;
};
''', [('$checker', 5, 'regex', ['rx_all'])], {'rx_all': r'''my $_ghost_rx_5_22 = qr/^\d+$/;

my $checker = sub {
    my ($value) = @_;
    return $value =~ $_ghost_rx_5_22;
};
'''}),
    ('regex_brace_delimiter', '''sub path_ok {
    my ($path) = @_;
    return $path =~ qr{^/[A-Za-z0-9_/]*$};
}
''', [('path_ok', 5, 'regex', ['rx_all'])], {'rx_all': '''my $_ghost_rx_5_21 = qr{^/[A-Za-z0-9_/]*$};

sub path_ok {
    my ($path) = @_;
    return $path =~ $_ghost_rx_5_21;
}
'''}),
    ('regex_escaped_sigil', r'''sub at_line {
    my ($line) = @_;
    return $line =~ qr/^\@[a-z]+$/;
}
''', [('at_line', 5, 'regex', ['rx_all'])], {'rx_all': r'''my $_ghost_rx_5_21 = qr/^\@[a-z]+$/;

sub at_line {
    my ($line) = @_;
    return $line =~ $_ghost_rx_5_21;
}
'''}),
    ('invariant_top_level', '''my $prefix = 'ab';
my $total = 0;
for my $i (1 .. 3) {
    $total += length($prefix);
}
''', [('module', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''my $prefix = 'ab';
my $total = 0;
my $_ghost_invariant_5 = length($prefix);
for my $i (1 .. 3) {
    $total += $_ghost_invariant_5;
}
'''}),
    ('invariant_in_sub', '''sub join_lower {
    my ($prefix, @items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
    }
    return $out;
}
''', [('join_lower', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''sub join_lower {
    my ($prefix, @items) = @_;
    my $out = '';
    my $_ghost_invariant_6 = lc($prefix);
    for my $item (@items) {
        $out .= $_ghost_invariant_6 . $item;
    }
    return $out;
}
'''}),
    ('invariant_in_anonymous_sub', '''my $worker = sub {
    my ($label, @rows) = @_;
    my $sum = 0;
    foreach my $row (@rows) {
        $sum += length($label) + $row;
    }
    return $sum;
};
''', [('$worker', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''my $worker = sub {
    my ($label, @rows) = @_;
    my $sum = 0;
    my $_ghost_invariant_6 = length($label);
    foreach my $row (@rows) {
        $sum += $_ghost_invariant_6 + $row;
    }
    return $sum;
};
'''}),
    ('invariant_do_while', '''sub once {
    my ($value) = @_;
    my $n = 0;
    do {
        $n += abs($value);
    } while ($n < 3);
    return $n;
}
''', [('once', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''sub once {
    my ($value) = @_;
    my $n = 0;
    my $_ghost_invariant_6 = abs($value);
    do {
        $n += $_ghost_invariant_6;
    } while ($n < 3);
    return $n;
}
'''}),
    ('invariant_labeled_loop', '''sub scan {
    my ($needle, @rows) = @_;
    my $hits = 0;
    OUTER: for my $row (@rows) {
        $hits += length($needle) + $row;
    }
    return $hits;
}
''', [('scan', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''sub scan {
    my ($needle, @rows) = @_;
    my $hits = 0;
    my $_ghost_invariant_6 = length($needle);
    OUTER: for my $row (@rows) {
        $hits += $_ghost_invariant_6 + $row;
    }
    return $hits;
}
'''}),
    ('invariant_builtins', '''sub math {
    my ($n, @xs) = @_;
    my $out = 0;
    for my $x (@xs) {
        $out += int($n);
    }
    for my $x (@xs) {
        $out += sqrt($n);
    }
    for my $x (@xs) {
        $out += log($n);
    }
    for my $x (@xs) {
        $out += exp($n);
    }
    $out += uc($n);
    return $out;
}
''', [('math', 6, 'invariant', ['invariant_6']), ('math', 9, 'invariant', ['invariant_9']),
       ('math', 12, 'invariant', ['invariant_12']), ('math', 15, 'invariant', ['invariant_15'])], {
        'invariant_6': '''sub math {
    my ($n, @xs) = @_;
    my $out = 0;
    my $_ghost_invariant_6 = int($n);
    for my $x (@xs) {
        $out += $_ghost_invariant_6;
    }
    for my $x (@xs) {
        $out += sqrt($n);
    }
    for my $x (@xs) {
        $out += log($n);
    }
    for my $x (@xs) {
        $out += exp($n);
    }
    $out += uc($n);
    return $out;
}
''',
        'invariant_9': '''sub math {
    my ($n, @xs) = @_;
    my $out = 0;
    for my $x (@xs) {
        $out += int($n);
    }
    my $_ghost_invariant_9 = sqrt($n);
    for my $x (@xs) {
        $out += $_ghost_invariant_9;
    }
    for my $x (@xs) {
        $out += log($n);
    }
    for my $x (@xs) {
        $out += exp($n);
    }
    $out += uc($n);
    return $out;
}
''',
        'invariant_12': '''sub math {
    my ($n, @xs) = @_;
    my $out = 0;
    for my $x (@xs) {
        $out += int($n);
    }
    for my $x (@xs) {
        $out += sqrt($n);
    }
    my $_ghost_invariant_12 = log($n);
    for my $x (@xs) {
        $out += $_ghost_invariant_12;
    }
    for my $x (@xs) {
        $out += exp($n);
    }
    $out += uc($n);
    return $out;
}
''',
        'invariant_15': '''sub math {
    my ($n, @xs) = @_;
    my $out = 0;
    for my $x (@xs) {
        $out += int($n);
    }
    for my $x (@xs) {
        $out += sqrt($n);
    }
    for my $x (@xs) {
        $out += log($n);
    }
    my $_ghost_invariant_15 = exp($n);
    for my $x (@xs) {
        $out += $_ghost_invariant_15;
    }
    $out += uc($n);
    return $out;
}
'''}),
    ('neg_dynamic_regex', '''sub f {
    my ($s, $pat) = @_;
    return $s =~ qr/$pat/;
}
''', [], {}),
    ('neg_regex_modifier', '''sub f {
    my ($s) = @_;
    return $s =~ qr/^[a-z]+$/i;
}
''', [], {}),
    ('neg_plain_match', '''sub f {
    my ($s) = @_;
    return $s =~ /^[a-z]+$/;
}
''', [], {}),
    ('neg_other_operators', '''sub f {
    my ($s) = @_;
    $s =~ m/^a$/;
    $s =~ s/a/b/g;
    my $x = $s;
    $x =~ tr/a/b/;
    return $x;
}
''', [], {}),
    ('neg_quote_operators', '''sub f {
    my ($s) = @_;
    my $q = q/^a$/;
    my @w = qw(a b);
    my $x = qx/echo hi/;
    my $d = "a $q";
    return $q . join('', @w) . $x . $d;
}
''', [], {}),
    ('neg_qr_at_file_scope', '''my $re = qr/^[a-z]+$/;
sub f {
    my ($s) = @_;
    return $s =~ $re;
}
''', [], {}),
    ('neg_regex_already_hoisted', '''my $_ghost_rx_6_18 = qr/^a$/;
sub f {
    my ($s) = @_;
    return $s =~ qr/^a$/;
}
''', [], {}),
    ('neg_regex_pragma_after_code', '''my $x = 1;
use re '/x';
sub f {
    my ($s) = @_;
    return $s =~ qr/^[a-z]+$/;
}
''', [], {}),
    ('neg_qr_nested_sub', '''sub outer {
    sub inner {
        return 'x' =~ qr/^x$/;
    }
    return inner();
}
''', [], {}),
    ('neg_qr_anonymous_nested', '''sub outer {
    my $cb = sub {
        return 'x' =~ qr/^x$/;
    };
    return $cb->();
}
''', [], {}),
    ('neg_invariant_loop_variable', '''sub f {
    my (@prefixes) = @_;
    my $out = '';
    for my $prefix (@prefixes) {
        $out .= lc($prefix);
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_written', '''sub f {
    my ($prefix, @items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
        $prefix = $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_passed_to_call', '''sub f {
    my ($prefix, @items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
        observe($prefix);
    }
    return $out;
}
sub observe { return $_[0]; }
''', [], {}),
    ('neg_invariant_defined_by_file', '''sub lc { return 'shadow'; }
sub f {
    my ($prefix, @items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_method_call', '''sub f {
    my ($obj, @items) = @_;
    my $out = 0;
    for my $item (@items) {
        $out += $obj->length($item);
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_receiver_alias', '''sub f {
    my ($obj, @items) = @_;
    my $out = 0;
    for my $item (@items) {
        $out += length($obj) + $item;
    }
    $obj->prepare;
    return $out;
}
''', [], {}),
    ('neg_invariant_our', '''our $prefix = 'ab';
sub f {
    my (@items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_local', '''our $prefix = 'ab';
sub f {
    my (@items) = @_;
    local $prefix;
    my $out = '';
    for my $item (@items) {
        $out .= lc($prefix) . $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_underscore', '''sub f {
    my (@items) = @_;
    my $out = '';
    for my $item (@items) {
        $out .= lc($_) . $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_empty_loop', '''sub f {
    my ($x) = @_;
    my @items = (1, 2);
    for my $i (@items) {
    }
    return $x;
}
''', [], {}),
    ('neg_invariant_condition_only', '''sub f {
    my ($text) = @_;
    while (length($text) > 0) {
        last;
    }
    return $text;
}
''', [], {}),
    ('neg_invariant_already_hoisted', '''sub f {
    my ($label, @items) = @_;
    my $out = '';
    my $_ghost_invariant_7 = length($label);
    for my $item (@items) {
        $out .= $_ghost_invariant_7 . $item;
    }
    return $out;
}
''', [], {}),
    ('neg_invariant_dynamic_arg', '''sub f {
    my ($obj, @items) = @_;
    my $out = 0;
    for my $item (@items) {
        $out += length($obj->{name}) + $item;
    }
    return $out;
}
''', [], {}),
]


class Perl(unittest.TestCase):
    def test_pack_shape(self):
        self.assertEqual(perl.LANGUAGE, 'perl')
        self.assertEqual(perl.NAME, 'Perl')
        self.assertEqual(perl.EXTENSIONS, ('.pl', '.pm', '.t'))
        self.assertEqual(perl.FAMILIES, ('regex', 'invariant'))
        self.assertIn('blib', perl.SKIP_DIRS)

    def test_sites_and_patches_match_hand_written_expectations(self):
        for k, (name, body, want, patched) in enumerate(CASES):
            pkg = 'F%d' % k
            with self.subTest(name):
                sites = perl.discover(unit(body, pkg))
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], unit(text, pkg))

    def test_file_scope_declaration_follows_leading_headers(self):
        src = '#!/usr/bin/perl\nuse strict;\nsub f {\n    my ($s) = @_;\n    return $s =~ qr/^a$/;\n}\n'
        sites = perl.discover(src)
        got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
        self.assertEqual(got, [('f', 5, 'regex', ['rx_all'])])
        self.assertEqual(sites[0].variants['rx_all'],
                         '#!/usr/bin/perl\nuse strict;\nmy $_ghost_rx_5_18 = qr/^a$/;\n\n'
                         'sub f {\n    my ($s) = @_;\n    return $s =~ $_ghost_rx_5_18;\n}\n')
        plain = "sub f {\n    return 'a' =~ qr/^a$/;\n}\n"
        sites = perl.discover(plain)
        self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                         [('f', 2, 'regex', ['rx_all'])])
        self.assertEqual(sites[0].variants['rx_all'],
                         "my $_ghost_rx_2_19 = qr/^a$/;\n\n"
                         "sub f {\n    return 'a' =~ $_ghost_rx_2_19;\n}\n")

    def test_full_patches_report_nothing_again(self):
        for k, (name, body, want, patched) in enumerate(CASES):
            if not want:
                continue
            pkg = 'F%d' % k
            for variant, text in patched.items():
                if not (variant == 'rx_all' or (len(want) == 1 and variant.startswith('invariant_'))):
                    continue
                with self.subTest(name=name, variant=variant):
                    self.assertEqual(perl.discover(unit(text, pkg)), [])

    def test_original_and_patched_fixtures_compile(self):
        sources = {}
        for k, (name, body, _, patched) in enumerate(CASES):
            pkg = 'F%d' % k
            sources[pkg] = unit(body, pkg)
            for variant, text in patched.items():
                sources['%s%s' % (pkg, variant.replace('_', ''))] = unit(text, pkg)
        result = compiles_with_perl(sources)
        if result is None:
            self.skipTest('perl is not available')
        self.assertTrue(result[0], result[1])

    def test_pod_and_data_sections_are_read_as_comments(self):
        self.assertEqual(perl.discover('=pod\n\nsub f { return qr/^a$/; }\n'), [])
        self.assertEqual(perl.discover("sub f {\n    my ($s) = @_;\n    return $s;\n}\n__DATA__\nqr/^a$/\n"), [])

    def test_unsupported_literals_are_lex_errors(self):
        for src in ("my $x = <<EOF;\nhello\nEOF\n", "print <<'END';\nhi\nEND\n",
                    'format STDOUT =\n.\n'):
            with self.subTest(src=src), self.assertRaises(LexError):
                perl.discover(src)

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('my $s = "open\n', "my $s = 'open\n", 'my $q = q(open\n', 'my $r = qr{open\n',
                    'my $r = qr/a\n', 'my $b = `open\n', 'sub f {\n', 'sub f { }\n}\n', '}\n',
                    'sub f ( { }\n', 'my @a = (1, 2;\n', 'my $h = { a => 1;\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                perl.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
