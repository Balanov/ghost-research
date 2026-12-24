"""JavaScript and TypeScript: what the scanner must find, patch and leave alone.

Every expectation is written by hand. A case fails when the scanner reports a
different site list or a patch that differs by one character.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import javascript as js
from support import parses_with_node, typechecks_with_tsc

# name, path, source, [(function, line, family, sorted variants)], {variant: patched source}
CASES = [
    ('loop_lower', 'a.js', '''function labels(prefix, items) {
  const out = [];
  for (const item of items) {
    out.push(prefix.toLowerCase() + item);
  }
  return out;
}
''', [('labels', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function labels(prefix, items) {
  const out = [];
  const _ghost_invariant_3 = prefix.toLowerCase();
  for (const item of items) {
    out.push(_ghost_invariant_3 + item);
  }
  return out;
}
'''}),
    ('while_upper', 'a.js', '''function shout(prefix, count) {
  let text = "";
  while (text.length < count) {
    text += prefix.toUpperCase();
  }
  return text;
}
''', [('shout', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function shout(prefix, count) {
  let text = "";
  const _ghost_invariant_3 = prefix.toUpperCase();
  while (text.length < count) {
    text += _ghost_invariant_3;
  }
  return text;
}
'''}),
    ('foreach_trim', 'a.js', '''function wrap(prefix, items) {
  const list = ["a", "b"];
  const out = [];
  list.forEach((item) => {
    out.push(item + prefix.trim());
  });
  return out;
}
''', [('wrap', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''function wrap(prefix, items) {
  const list = ["a", "b"];
  const out = [];
  const _ghost_invariant_4 = prefix.trim();
  list.forEach((item) => {
    out.push(item + _ghost_invariant_4);
  });
  return out;
}
'''}),
    ('map_encode', 'a.js', '''function links(prefix, raw) {
  const items = raw.split(",");
  return items.map((item) => encodeURIComponent(prefix) + item);
}
''', [('links', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function links(prefix, raw) {
  const items = raw.split(",");
  const _ghost_invariant_3 = encodeURIComponent(prefix);
  return items.map((item) => _ghost_invariant_3 + item);
}
'''}),
    ('regex_new', 'a.mjs', '''export function isValid(code) {
  return new RegExp("^[A-Z]{3}$", "i").test(code);
}
''', [('isValid', 2, 'regex', ['pattern_all'])], {'pattern_all': '''const _ghost_rx_2_10 = new RegExp("^[A-Z]{3}$", "i");
export function isValid(code) {
  return _ghost_rx_2_10.test(code);
}
'''}),
    ('regex_two', 'a.js', '''function check(a, b) {
  const digits = new RegExp("[0-9]+");
  const words = new RegExp("[a-z]+", "i");
  return digits.test(a) && words.test(b);
}
''', [('check', 2, 'regex', ['pattern_2_18', 'pattern_3_17', 'pattern_all'])], {
        'pattern_all': '''const _ghost_rx_2_18 = new RegExp("[0-9]+");
const _ghost_rx_3_17 = new RegExp("[a-z]+", "i");
function check(a, b) {
  const digits = _ghost_rx_2_18;
  const words = _ghost_rx_3_17;
  return digits.test(a) && words.test(b);
}
''',
        'pattern_2_18': '''const _ghost_rx_2_18 = new RegExp("[0-9]+");
function check(a, b) {
  const digits = _ghost_rx_2_18;
  const words = new RegExp("[a-z]+", "i");
  return digits.test(a) && words.test(b);
}
''',
        'pattern_3_17': '''const _ghost_rx_3_17 = new RegExp("[a-z]+", "i");
function check(a, b) {
  const digits = new RegExp("[0-9]+");
  const words = _ghost_rx_3_17;
  return digits.test(a) && words.test(b);
}
'''}),
    ('intl_money', 'a.js', '''function money(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
}
''', [('money', 2, 'construct', ['construct_all'])], {'construct_all': '''const _ghost_intl_2_10 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
function money(value) {
  return _ghost_intl_2_10.format(value);
}
'''}),
    ('ts_join', 'a.ts', '''export function join(prefix: string, items: string[]): string[] {
  return items.map((item: string): string => prefix.toLowerCase() + item);
}
''', [('join', 2, 'invariant', ['invariant_2'])], {'invariant_2': '''export function join(prefix: string, items: string[]): string[] {
  const _ghost_invariant_2 = prefix.toLowerCase();
  return items.map((item: string): string => _ghost_invariant_2 + item);
}
'''}),
    ('ts_regex', 'a.ts', '''export function isValid(code: string): boolean {
  return new RegExp("^[A-Z]{3}$", "i").test(code);
}
''', [('isValid', 2, 'regex', ['pattern_all'])], {'pattern_all': '''const _ghost_rx_2_10 = new RegExp("^[A-Z]{3}$", "i");
export function isValid(code: string): boolean {
  return _ghost_rx_2_10.test(code);
}
'''}),
    ('ts_class', 'a.ts', '''export class Validator {
  private readonly limit: number;
  constructor(limit: number) {
    this.limit = limit;
  }
  check(code: string): boolean {
    return new RegExp("^[a-z]+$").test(code);
  }
}
''', [('check', 7, 'regex', ['pattern_all'])], {'pattern_all': '''const _ghost_rx_7_12 = new RegExp("^[a-z]+$");
export class Validator {
  private readonly limit: number;
  constructor(limit: number) {
    this.limit = limit;
  }
  check(code: string): boolean {
    return _ghost_rx_7_12.test(code);
  }
}
'''}),
    ('ts_arrow', 'a.ts', '''export const labels = (prefix: string, items: string[]): string[] => {
  const out: string[] = [];
  for (const item of items) {
    out.push(prefix.toLowerCase() + item);
  }
  return out;
};
''', [('labels', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''export const labels = (prefix: string, items: string[]): string[] => {
  const out: string[] = [];
  const _ghost_invariant_3 = prefix.toLowerCase();
  for (const item of items) {
    out.push(_ghost_invariant_3 + item);
  }
  return out;
};
'''}),
    ('ts_as_cast', 'a.ts', '''export function count(raw: unknown, prefix: string): number {
  const items = raw as string[];
  let n = 0;
  for (const item of items) {
    n += prefix.trim().length + item.length;
  }
  return n;
}
''', [('count', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''export function count(raw: unknown, prefix: string): number {
  const items = raw as string[];
  let n = 0;
  const _ghost_invariant_4 = prefix.trim();
  for (const item of items) {
    n += _ghost_invariant_4.length + item.length;
  }
  return n;
}
'''}),
    ('ts_readonly', 'a.ts', '''export function join(prefix: string, items: ReadonlyArray<string>): string {
  return items.map((item) => prefix.toLowerCase() + item).join("");
}
''', [('join', 2, 'invariant', ['invariant_2'])], {'invariant_2': '''export function join(prefix: string, items: ReadonlyArray<string>): string {
  const _ghost_invariant_2 = prefix.toLowerCase();
  return items.map((item) => _ghost_invariant_2 + item).join("");
}
'''}),
    ('ts_generic', 'a.ts', '''export function first<T>(items: T[], fallback: T): T {
  for (const item of items) {
    if (item !== undefined) {
      return item;
    }
  }
  return fallback;
}
''', [], {}),
    ('ts_interface_enum', 'a.ts', '''export interface Options {
  readonly pattern: string;
  flags?: string;
}
export enum Mode {
  Fast = 1,
  Slow = 2,
}
export function build(options: Options, mode: Mode): RegExp {
  return new RegExp(options.pattern, mode === Mode.Fast ? "i" : undefined);
}
''', [], {}),
    # A non-null assertion is not looked through: the receiver is not a bare name.
    ('neg_ts_non_null', 'a.ts', '''export function shout(prefix: string | null, items: string[]): string[] {
  return items.map((item) => prefix!.toUpperCase() + item);
}
''', [], {}),
    ('nested_function', 'a.js', '''function outer() {
  function inner() {
    return new RegExp("x").test("x");
  }
  return inner;
}
''', [('inner', 3, 'regex', ['pattern_all'])], {'pattern_all': '''const _ghost_rx_3_12 = new RegExp("x");
function outer() {
  function inner() {
    return _ghost_rx_3_12.test("x");
  }
  return inner;
}
'''}),
    ('map_callback_regex', 'a.js', '''items.map((x) => new RegExp("x").test(x));
''', [('anonymous', 1, 'regex', ['pattern_all'])], {'pattern_all': '''const _ghost_rx_1_18 = new RegExp("x");
items.map((x) => _ghost_rx_1_18.test(x));
'''}),
    ('do_while_upper', 'a.js', '''function shout(prefix, count) {
  let text = "";
  do {
    text += prefix.toUpperCase();
  } while (text.length < count);
  return text;
}
''', [('shout', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''function shout(prefix, count) {
  let text = "";
  const _ghost_invariant_3 = prefix.toUpperCase();
  do {
    text += _ghost_invariant_3;
  } while (text.length < count);
  return text;
}
'''}),
    ('neg_loop_var', 'a.js', '''function labels(prefixes) {
  const out = [];
  for (const prefix of prefixes) {
    out.push(prefix.toLowerCase());
  }
  return out;
}
''', [], {}),
    ('neg_assigned', 'a.js', '''function labels(prefix, items) {
  const out = [];
  for (const item of items) {
    out.push(prefix.toLowerCase() + item);
    prefix = item;
  }
  return out;
}
''', [], {}),
    ('neg_method_arg', 'a.js', '''function labels(prefix, items) {
  const out = [];
  for (const item of items) {
    out.push(prefix.toLowerCase(item));
  }
  return out;
}
''', [], {}),
    ('neg_regex_global', 'a.js', '''function isValid(code) {
  return new RegExp("a", "g").test(code);
}
''', [], {}),
    ('neg_regex_dynamic', 'a.js', '''function isValid(code, pattern) {
  return new RegExp(pattern).test(code);
}
''', [], {}),
    ('neg_regex_toplevel', 'a.js', '''const re = new RegExp("x");
function isValid(code) {
  return re.test(code);
}
''', [], {}),
    ('neg_regex_literal', 'a.js', '''function isValid(code) {
  return /x/.test(code);
}
''', [], {}),
    ('neg_closure', 'a.js', '''function later(prefix, items) {
  for (const item of items) {
    setTimeout(() => console.log(prefix.toLowerCase(), item), 10);
  }
}
''', [], {}),
    ('neg_intl_dynamic', 'a.js', '''function money(value, locale, options) {
  return new Intl.NumberFormat(locale, options).format(value);
}
''', [], {}),
    ('neg_shadow_math', 'a.js', '''function run(Math, items, x) {
  for (const item of items) {
    items.push(Math.floor(x) + item);
  }
}
''', [], {}),
    ('neg_conditional', 'a.js', '''function maybe(prefix, items, flag) {
  const out = [];
  if (flag) for (const item of items) {
    out.push(prefix.toLowerCase() + item);
  }
  return out;
}
''', [], {}),
    ('neg_map_untyped', 'a.js', '''function render(prefix, items) {
  return items.map((item) => prefix.toLowerCase() + item);
}
''', [], {}),
    ('neg_no_init', 'a.js', '''function run(items) {
  let prefix;
  for (const item of items) {
    prefix = item;
    console.log(prefix.toLowerCase());
  }
}
''', [], {}),
    ('neg_template_regex', 'a.js', '''function isValid(code, y) {
  return new RegExp(`x${y}`).test(code);
}
''', [], {}),
    ('neg_two_decls', 'a.js', '''function a(items) {
  const prefix = "x";
  for (const item of items) {
    console.log(prefix.toLowerCase(), item);
  }
}
function b(items) {
  const prefix = "y";
  for (const item of items) {
    console.log(prefix.toUpperCase(), item);
  }
}
''', [], {}),
    ('neg_async', 'a.js', '''function load(prefix, items) {
  const list = ["a"];
  return list.map(async (item) => {
    await Promise.resolve();
    return prefix.toLowerCase() + item;
  });
}
''', [], {}),
    ('neg_in_string_comment', 'a.js', '''// new RegExp("x")
const s = "new RegExp('x')";
function f() {
  return s;
}
''', [], {}),
    ('neg_division', 'a.js', '''function ratio(a, b) {
  return a / b / 2;
}
''', [], {}),
]


class JavaScript(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, path, src, want, patched in CASES:
            with self.subTest(name):
                sites = js.discover(src, path)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_original_and_patched_fixtures_parse_with_node(self):
        for name, path, src, _, patched in CASES:
            for label, text in [(name, src)] + [(name + ':' + k, v) for k, v in patched.items()]:
                result = parses_with_node(text, Path(path).suffix)
                if result is not None:
                    with self.subTest(label):
                        self.assertTrue(result[0], result[1])

    def test_typescript_fixtures_typecheck_with_tsc(self):
        sources = {}
        for name, path, src, _, patched in CASES:
            if not path.endswith('.ts'):
                continue
            sources[name + '.ts'] = src
            for k, v in patched.items():
                sources['%s_%s.ts' % (name, k)] = v
        result = typechecks_with_tsc(sources)
        if result is None:
            self.skipTest('no TypeScript in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('function f() { return "x; }\n', 'function f() {\n', 'const a = 1; }\n',
                    'const t = `abc;\n', '/* open\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                js.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
