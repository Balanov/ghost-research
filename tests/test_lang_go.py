"""Go: what the scanner must find, patch and leave alone.

Every expectation is written by hand. A case fails when the scanner reports a
different site list or a patch that differs by one character.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import go
from support import compiles_with_go, parses_with_gofmt

# A parameter may shadow an imported package, so this fixture cannot compile by design.
NOT_COMPILED = {'neg_shadow'}

CASES = [
    ('loop_lower', '''package sample

import "strings"

func Labels(prefix string, items []string) []string {
	var out []string
	for _, item := range items {
		out = append(out, strings.ToLower(prefix)+item)
	}
	return out
}
''', [('Labels', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''package sample

import "strings"

func Labels(prefix string, items []string) []string {
	var out []string
	_ghost_invariant_7 := strings.ToLower(prefix)
	for _, item := range items {
		out = append(out, _ghost_invariant_7+item)
	}
	return out
}
'''}),
    ('regex_func', '''package sample

import "regexp"

func Valid(code string) bool {
	return regexp.MustCompile("^[A-Z]{3}$").MatchString(code)
}
''', [('Valid', 6, 'regex', ['pattern_all'])], {'pattern_all': '''package sample

import "regexp"

var _ghost_rx_6_9 = regexp.MustCompile("^[A-Z]{3}$")

func Valid(code string) bool {
	return _ghost_rx_6_9.MatchString(code)
}
'''}),
    ('regex_method', '''package sample

import "regexp"

// Valid reports whether code has three digits.
func (v *Verifier) Valid(code string) bool {
	re := regexp.MustCompile(`^[0-9]{3}$`)
	return re.MatchString(code)
}

type Verifier struct{}
''', [('Valid', 7, 'regex', ['pattern_all'])], {'pattern_all': '''package sample

import "regexp"

var _ghost_rx_7_8 = regexp.MustCompile(`^[0-9]{3}$`)

// Valid reports whether code has three digits.
func (v *Verifier) Valid(code string) bool {
	re := _ghost_rx_7_8
	return re.MatchString(code)
}

type Verifier struct{}
'''}),
    ('regex_two', '''package sample

import "regexp"

func Check(a, b string) bool {
	digits := regexp.MustCompile("[0-9]+")
	words := regexp.MustCompile(`[a-z]+`)
	return digits.MatchString(a) && words.MatchString(b)
}
''', [('Check', 6, 'regex', ['pattern_6_12', 'pattern_7_11', 'pattern_all'])], {
        'pattern_all': '''package sample

import "regexp"

var _ghost_rx_6_12 = regexp.MustCompile("[0-9]+")
var _ghost_rx_7_11 = regexp.MustCompile(`[a-z]+`)

func Check(a, b string) bool {
	digits := _ghost_rx_6_12
	words := _ghost_rx_7_11
	return digits.MatchString(a) && words.MatchString(b)
}
''',
        'pattern_6_12': '''package sample

import "regexp"

var _ghost_rx_6_12 = regexp.MustCompile("[0-9]+")

func Check(a, b string) bool {
	digits := _ghost_rx_6_12
	words := regexp.MustCompile(`[a-z]+`)
	return digits.MatchString(a) && words.MatchString(b)
}
'''}),
    ('range_call', '''package sample

import "strings"

func getItems() []string {
	return nil
}

func Names(prefix string) []string {
	var out []string
	for _, item := range getItems() {
		out = append(out, strings.ToUpper(prefix)+item)
	}
	return out
}
''', [('Names', 11, 'invariant', ['invariant_11'])], {'invariant_11': '''package sample

import "strings"

func getItems() []string {
	return nil
}

func Names(prefix string) []string {
	var out []string
	_ghost_invariant_11 := strings.ToUpper(prefix)
	for _, item := range getItems() {
		out = append(out, _ghost_invariant_11+item)
	}
	return out
}
'''}),
    ('composite_header', '''package sample

import "strings"

func Run(prefix string) int {
	total := 0
	for _, v := range []int{1, 2} {
		total += v + len(strings.ToLower(prefix))
	}
	return total
}
''', [('Run', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''package sample

import "strings"

func Run(prefix string) int {
	total := 0
	_ghost_invariant_7 := strings.ToLower(prefix)
	for _, v := range []int{1, 2} {
		total += v + len(_ghost_invariant_7)
	}
	return total
}
'''}),
    ('neg_loop_var', '''package sample

import "strings"

func Labels(prefixes []string) []string {
	var out []string
	for _, prefix := range prefixes {
		out = append(out, strings.ToLower(prefix))
	}
	return out
}
''', [], {}),
    ('neg_assigned', '''package sample

import "strings"

func Labels(prefix string, items []string) []string {
	var out []string
	for _, item := range items {
		out = append(out, strings.ToLower(prefix)+item)
		prefix = item
	}
	return out
}
''', [], {}),
    ('neg_closure', '''package sample

import (
	"fmt"
	"strings"
)

func Run(prefix string, items []string) {
	for _, item := range items {
		go func() {
			fmt.Println(strings.ToLower(prefix), item)
		}()
	}
}
''', [], {}),
    ('neg_regex_dynamic', '''package sample

import "regexp"

func Valid(code, pattern string) bool {
	return regexp.MustCompile(pattern).MatchString(code)
}
''', [], {}),
    ('neg_regex_literal', '''package sample

import "regexp"

func Make() func(string) bool {
	return func(s string) bool {
		return regexp.MustCompile("x").MatchString(s)
	}
}
''', [], {}),
    ('nested_call', '''package sample

import "strings"

func Labels(prefix string, items []string) []string {
	var out []string
	for _, item := range items {
		out = append(out, strings.ToLower(strings.TrimSpace(prefix))+item)
	}
	return out
}
''', [('Labels', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''package sample

import "strings"

func Labels(prefix string, items []string) []string {
	var out []string
	_ghost_invariant_7 := strings.TrimSpace(prefix)
	for _, item := range items {
		out = append(out, strings.ToLower(_ghost_invariant_7)+item)
	}
	return out
}
'''}),
    ('neg_shadow', '''package sample

import "strings"

func Labels(strings []string, prefix string) []string {
	var out []string
	for _, item := range strings {
		out = append(out, strings.ToLower(prefix)+item)
	}
	return out
}
''', [], {}),
    ('neg_toplevel_regex', '''package sample

import "regexp"

var re = regexp.MustCompile("x")

func Valid(code string) bool {
	return re.MatchString(code)
}
''', [], {}),
    ('neg_in_raw_string', '''package sample

import "regexp"

var doc = `use regexp.MustCompile("x")`

func Valid(code string) bool {
	return regexp.MustCompile("^[a-z]+$").MatchString(code)
}
''', [('Valid', 8, 'regex', ['pattern_all'])], {'pattern_all': '''package sample

import "regexp"

var doc = `use regexp.MustCompile("x")`

var _ghost_rx_8_9 = regexp.MustCompile("^[a-z]+$")

func Valid(code string) bool {
	return _ghost_rx_8_9.MatchString(code)
}
'''}),
]


class Go(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = go.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_original_and_patched_fixtures_parse_with_gofmt(self):
        for name, src, _, patched in CASES:
            for label, text in [(name, src)] + [(name + ':' + k, v) for k, v in patched.items()]:
                result = parses_with_gofmt(text)
                if result is not None:
                    with self.subTest(label):
                        self.assertTrue(result[0], result[1])

    def test_original_and_patched_fixtures_compile_with_go(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['f%d' % k] = src
            for variant, text in patched.items():
                sources['f%d%s' % (k, variant.replace('_', ''))] = text
        result = compiles_with_go(sources, skip={'f%d' % [c[0] for c in CASES].index('neg_shadow')})
        if result is None:
            self.skipTest('no Go on PATH')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('package p\nfunc f() { return "x }\n', 'package p\nfunc f() {\n',
                    "package p\nvar r = 'a\n"):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                go.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
