"""Rust: what the scanner must find, patch and leave alone.

Every expectation is written by hand. Each fixture is wrapped in HEAD (three
lines), so a fixture line N is line N + 3 in the scanned source. The compile
test builds every fixture and every patched fixture as a module of one real
crate with the regex dependency and #![deny(non_upper_case_globals)], so a
patch that only looks right fails.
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
from ghostscan.langs import rust

HEAD = 'use regex::Regex;\nuse std::sync::OnceLock;\n\n'
LAZY = 'use regex::Regex;\nuse std::sync::LazyLock;\n\n'


def unit(body, head=None):
    return (HEAD if head is None else head) + body


def compiles_with_rust(sources, root_dir=ROOT):
    """sources: [Rust source]. Returns None without a Rust toolchain in .toolchains."""
    tool = None
    for base in (root_dir.parent, root_dir.parent.parent):
        if (base / '.toolchains').is_dir():
            tool = base / '.toolchains'
            break
    if tool is None:
        return None
    hits = sorted((tool / 'rust').glob('rustup/toolchains/*/bin/cargo.exe'))
    if not hits:
        return None
    cargo = hits[0]
    env = dict(os.environ, RUSTUP_HOME=str(tool / 'rust' / 'rustup'),
               CARGO_HOME=str(tool / 'rust' / 'cargo'),
               CARGO_TARGET_DIR=str(tool / 'home' / 'rust-target'))
    env['PATH'] = str(cargo.parent) + os.pathsep + env.get('PATH', '')
    (tool / 'home' / 'rust-target').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / 'src').mkdir()
        (base / 'Cargo.toml').write_text(
            '[package]\nname = "ghost_fixtures"\nversion = "0.1.0"\nedition = "2021"\n'
            '[lib]\npath = "src/lib.rs"\n\n[dependencies]\nregex = "1"\n', encoding='utf8')
        mods = []
        for k, text in enumerate(sources):
            name = 'm%d' % k
            (base / 'src' / (name + '.rs')).write_text(text, encoding='utf8', newline='')
            mods.append('mod %s;' % name)
        (base / 'src' / 'lib.rs').write_text(
            '#![deny(non_upper_case_globals)]\n' + '\n'.join(mods) + '\n', encoding='utf8', newline='')
        cmd = [str(cargo), 'check', '--offline', '--quiet']
        try:
            r = subprocess.run(cmd, cwd=str(base), env=env, capture_output=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        out = (r.stdout + r.stderr).decode('utf8', 'replace')
        if r.returncode != 0 and ('offline' in out.lower() or 'no matching package' in out):
            try:
                r = subprocess.run([str(cargo), 'check', '--quiet'], cwd=str(base), env=env,
                                   capture_output=True, timeout=600)
            except (OSError, subprocess.TimeoutExpired) as exc:
                return False, str(exc)
            out = (r.stdout + r.stderr).decode('utf8', 'replace')
        return r.returncode == 0, out


# name, body, [(function, line in the wrapped source, family, sorted variants)], {variant: patched body}, head
CASES = [
    ('regex_unwrap_receiver', '''fn valid(code: &str) -> bool {
    Regex::new("^[A-Z]{3}$").unwrap().is_match(code)
}
''', [('valid', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn valid(code: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| Regex::new("^[A-Z]{3}$").unwrap()).is_match(code)
}
'''}, None),
    ('regex_expect_receiver', '''fn valid(code: &str) -> bool {
    Regex::new("^[a-z]+$").expect("bad pattern").is_match(code)
}
''', [('valid', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn valid(code: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| Regex::new("^[a-z]+$").expect("bad pattern")).is_match(code)
}
'''}, None),
    ('regex_qualified_raw', '''fn valid(code: &str) -> bool {
    regex::Regex::new(r"^[0-9]{2,4}$").unwrap().is_match(code)
}
''', [('valid', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn valid(code: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| regex::Regex::new(r"^[0-9]{2,4}$").unwrap()).is_match(code)
}
'''}, None),
    ('regex_impl_method', '''struct Checker;

impl Checker {
    fn valid(&self, code: &str) -> bool {
        Regex::new("^[a-z_]+$").unwrap().is_match(code)
    }
}
''', [('valid', 8, 'regex', ['pattern_all'])], {'pattern_all': '''struct Checker;

impl Checker {
    fn valid(&self, code: &str) -> bool {
        static _GHOST_RX_8_9: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
        _GHOST_RX_8_9.get_or_init(|| Regex::new("^[a-z_]+$").unwrap()).is_match(code)
    }
}
'''}, None),
    ('regex_two_calls', '''fn check(a: &str, b: &str) -> bool {
    Regex::new("[0-9]+").unwrap().is_match(a) && Regex::new("[a-z]+").expect("word pattern").is_match(b)
}
''', [('check', 5, 'regex', ['pattern_5_5', 'pattern_5_50', 'pattern_all'])], {
        'pattern_all': '''fn check(a: &str, b: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    static _GHOST_RX_5_50: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| Regex::new("[0-9]+").unwrap()).is_match(a) && _GHOST_RX_5_50.get_or_init(|| Regex::new("[a-z]+").expect("word pattern")).is_match(b)
}
''',
        'pattern_5_5': '''fn check(a: &str, b: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    static _GHOST_RX_5_50: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| Regex::new("[0-9]+").unwrap()).is_match(a) && Regex::new("[a-z]+").expect("word pattern").is_match(b)
}
''',
        'pattern_5_50': '''fn check(a: &str, b: &str) -> bool {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    static _GHOST_RX_5_50: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    Regex::new("[0-9]+").unwrap().is_match(a) && _GHOST_RX_5_50.get_or_init(|| Regex::new("[a-z]+").expect("word pattern")).is_match(b)
}
'''}, None),
    ('regex_nested_fn', '''fn outer(code: &str) -> bool {
    fn inner(s: &str) -> bool {
        Regex::new("^x").unwrap().is_match(s)
    }
    inner(code)
}
''', [('inner', 6, 'regex', ['pattern_all'])], {'pattern_all': '''fn outer(code: &str) -> bool {
    fn inner(s: &str) -> bool {
        static _GHOST_RX_6_9: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
        _GHOST_RX_6_9.get_or_init(|| Regex::new("^x").unwrap()).is_match(s)
    }
    inner(code)
}
'''}, None),
    ('regex_in_closure', '''fn outer(code: &str) -> bool {
    let f = |s: &str| Regex::new("^ab").unwrap().is_match(s);
    f(code)
}
''', [('outer', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn outer(code: &str) -> bool {
    static _GHOST_RX_5_23: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let f = |s: &str| _GHOST_RX_5_23.get_or_init(|| Regex::new("^ab").unwrap()).is_match(s);
    f(code)
}
'''}, None),
    ('regex_let_binding', '''fn valid(code: &str) -> bool {
    let re = Regex::new("^[a-z]+$").unwrap();
    re.is_match(code)
}
''', [('valid', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn valid(code: &str) -> bool {
    static _GHOST_RX_5_14: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let re = _GHOST_RX_5_14.get_or_init(|| Regex::new("^[a-z]+$").unwrap()).clone();
    re.is_match(code)
}
'''}, None),
    ('regex_argument_position', '''fn check(re: Regex, code: &str) -> bool {
    re.is_match(code)
}

fn digits(code: &str) -> bool {
    check(Regex::new("[0-9]+").unwrap(), code)
}
''', [('digits', 9, 'regex', ['pattern_all'])], {'pattern_all': '''fn check(re: Regex, code: &str) -> bool {
    re.is_match(code)
}

fn digits(code: &str) -> bool {
    static _GHOST_RX_9_11: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    check(_GHOST_RX_9_11.get_or_init(|| Regex::new("[0-9]+").unwrap()).clone(), code)
}
'''}, None),
    ('regex_return_position', '''fn build() -> Regex {
    Regex::new("^z$").unwrap()
}
''', [('build', 5, 'regex', ['pattern_all'])], {'pattern_all': '''fn build() -> Regex {
    static _GHOST_RX_5_5: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    _GHOST_RX_5_5.get_or_init(|| Regex::new("^z$").unwrap()).clone()
}
'''}, None),
    ('invariant_while_trim', '''fn join(prefix: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        out.push_str(prefix.trim());
        out.push_str(&items[i]);
        i += 1;
    }
    out
}
''', [('join', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn join(prefix: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    let _ghost_invariant_7 = prefix.trim();
    while i < items.len() {
        out.push_str(_ghost_invariant_7);
        out.push_str(&items[i]);
        i += 1;
    }
    out
}
'''}, None),
    ('invariant_loop_lowercase', '''fn join(prefix: &str, n: usize) -> String {
    let mut out = String::new();
    let mut i = n;
    loop {
        if i == 0 {
            break;
        }
        out.push_str(&prefix.to_lowercase());
        i -= 1;
    }
    out
}
''', [('join', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn join(prefix: &str, n: usize) -> String {
    let mut out = String::new();
    let mut i = n;
    let _ghost_invariant_7 = prefix.to_lowercase();
    loop {
        if i == 0 {
            break;
        }
        out.push_str(&_ghost_invariant_7);
        i -= 1;
    }
    out
}
'''}, None),
    ('invariant_while_len', '''fn total(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += prefix.len();
        i += 1;
    }
    n
}
''', [('total', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn total(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    let _ghost_invariant_7 = prefix.len();
    while i < items.len() {
        n += _ghost_invariant_7;
        i += 1;
    }
    n
}
'''}, None),
    ('invariant_while_is_empty', '''fn count(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        if prefix.is_empty() {
            n += 1;
        }
        i += 1;
    }
    n
}
''', [('count', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn count(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    let _ghost_invariant_7 = prefix.is_empty();
    while i < items.len() {
        if _ghost_invariant_7 {
            n += 1;
        }
        i += 1;
    }
    n
}
'''}, None),
    ('invariant_while_uppercase', '''fn shout(prefix: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        out.push_str(&prefix.to_uppercase());
        i += 1;
    }
    out
}
''', [('shout', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn shout(prefix: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    let _ghost_invariant_7 = prefix.to_uppercase();
    while i < items.len() {
        out.push_str(&_ghost_invariant_7);
        i += 1;
    }
    out
}
'''}, None),
    ('invariant_while_trim_start', '''fn first(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        out.push_str(word.trim_start());
        i += 1;
    }
    out
}
''', [('first', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn first(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    let _ghost_invariant_7 = word.trim_start();
    while i < items.len() {
        out.push_str(_ghost_invariant_7);
        i += 1;
    }
    out
}
'''}, None),
    ('invariant_while_trim_end', '''fn last(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        out.push_str(word.trim_end());
        i += 1;
    }
    out
}
''', [('last', 7, 'invariant', ['invariant_7'])], {'invariant_7': '''fn last(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    let _ghost_invariant_7 = word.trim_end();
    while i < items.len() {
        out.push_str(_ghost_invariant_7);
        i += 1;
    }
    out
}
'''}, None),
    ('invariant_for_trim', '''fn join(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    for item in items {
        out.push_str(word.trim());
        out.push_str(item);
    }
    out
}
''', [('join', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''fn join(word: &str, items: &[String]) -> String {
    let mut out = String::new();
    let _ghost_invariant_6 = word.trim();
    for item in items {
        out.push_str(_ghost_invariant_6);
        out.push_str(item);
    }
    out
}
'''}, None),
    ('neg_dynamic', '''fn valid(code: &str, pattern: &str) -> bool {
    Regex::new(pattern).unwrap().is_match(code)
}
''', [], {}, None),
    ('neg_nonliteral_arg', '''fn valid(code: &str, tag: &str) -> bool {
    Regex::new(&format!("^{}$", tag)).unwrap().is_match(code)
}
''', [], {}, None),
    ('neg_bare_call', '''fn valid(code: &str) -> bool {
    match Regex::new("^a$") {
        Ok(re) => re.is_match(code),
        Err(_) => false,
    }
}
''', [], {}, None),
    ('neg_expect_dynamic', '''fn valid(code: &str, msg: &str) -> bool {
    Regex::new("^a$").expect(msg).is_match(code)
}
''', [], {}, None),
    ('neg_other_tail', '''fn valid(code: &str) -> bool {
    match Regex::new("^a$").ok() {
        Some(re) => re.is_match(code),
        None => false,
    }
}
''', [], {}, None),
    ('neg_own_regex', '''struct Regex;

impl Regex {
    fn new(_pattern: &str) -> Result<Regex, ()> {
        Ok(Regex)
    }

    fn unwrap(self) -> Regex {
        self
    }

    fn is_match(&self, _text: &str) -> bool {
        false
    }
}

fn valid(code: &str) -> bool {
    Regex::new("^a$").unwrap().is_match(code)
}
''', [], {}, ''),
    ('neg_own_oncelock', '''struct OnceLock;

fn valid(code: &str) -> bool {
    Regex::new("^a$").unwrap().is_match(code)
}
''', [], {}, 'use regex::Regex;\n\n'),
    ('neg_own_len', '''struct Bag;

impl Bag {
    fn len(&self) -> usize {
        0
    }
}

fn total(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += prefix.len();
        i += 1;
    }
    n
}
''', [], {}, None),
    ('neg_written_after', '''fn join(mut prefix: &str, items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        out.push_str(prefix.trim());
        i += 1;
    }
    prefix = "done";
    out
}
''', [], {}, None),
    ('neg_loop_local', '''fn join(items: &[String]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < items.len() {
        let current = items[i].as_str();
        out.push_str(current.trim());
        i += 1;
    }
    out
}
''', [], {}, None),
    ('neg_for_loop_var', '''fn total(items: &[String]) -> usize {
    let mut n = 0;
    for item in items {
        n += item.len();
    }
    n
}
''', [], {}, None),
    ('neg_passed_to_call', '''fn take(text: &str) -> usize {
    text.len()
}

fn total(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += prefix.len() + take(prefix);
        i += 1;
    }
    n
}
''', [], {}, None),
    ('neg_receiver_pushed', '''fn total(items: &[i32]) -> usize {
    let mut buf: Vec<i32> = Vec::new();
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += buf.len();
        buf.push(items[i]);
        i += 1;
    }
    n
}
''', [], {}, None),
    ('neg_already_hoisted_construct', '''static CHECK: LazyLock<Regex> = LazyLock::new(|| Regex::new("^a$").unwrap());

fn valid(code: &str) -> bool {
    CHECK.is_match(code)
}
''', [], {}, LAZY),
    ('neg_anonymous_closure_static', '''static CHECK: LazyLock<Regex> = LazyLock::new(|| {
    let build = || Regex::new("^a$").unwrap();
    build()
});
''', [], {}, LAZY),
    ('neg_already_hoisted_invariant', '''fn count(prefix: &str, items: &[String]) -> usize {
    let width = prefix.len();
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += width + items[i].len();
        i += 1;
    }
    n
}
''', [], {}, None),
    ('neg_empty_loop', '''fn spin(n: usize) -> usize {
    let mut i = n;
    while i > 0 {}
    i += 1;
    i
}
''', [], {}, None),
    ('neg_while_condition', '''fn total(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < prefix.trim().len() {
        n += 1;
        i += 1;
    }
    let _ = items;
    n
}
''', [], {}, None),
    ('neg_two_calls_same_receiver', '''fn clean(prefix: &str, items: &[String]) -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < items.len() {
        n += prefix.trim_start().len() + prefix.trim_end().len();
        i += 1;
    }
    n
}
''', [], {}, None),
    ('neg_literal_forms', '''fn literals<'a>(text: &'a str, n: usize) -> usize {
    let ch = 'x';
    let quoted = '\\'';
    let emoji = '\\u{1F600}';
    let bytes = b"two
lines";
    let raw_bytes = br#"raw "bytes""#;
    let c_text = cr#"c "raw""#;
    let byte = b'x';
    let raw = r#"a "raw" string"#;
    /* outer /* nested */ comment */
    let mut i = 0;
    while i < n {
        if ch == 'z' {
            break;
        }
        i += 1;
    }
    i + text.len() + quoted.len_utf8() + emoji.len_utf8() + bytes.len()
        + raw_bytes.len() + c_text.to_bytes().len() + (byte as usize) + raw.len()
}
''', [], {}, None),
]


class Rust(unittest.TestCase):
    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched, head in CASES:
            with self.subTest(name):
                sites = rust.discover(unit(src, head))
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], unit(text, head))

    def test_patched_construct_sources_report_nothing_again(self):
        for name, src, want, patched, head in CASES:
            if 'pattern_all' not in patched:
                continue
            with self.subTest(name):
                again = rust.discover(unit(patched['pattern_all'], head))
                self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in again], [])

    def test_patched_invariant_sources_report_nothing_again(self):
        for name, src, want, patched, head in CASES:
            for variant, text in patched.items():
                if not variant.startswith('invariant'):
                    continue
                with self.subTest(name + ':' + variant):
                    again = rust.discover(unit(text, head))
                    self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in again], [])

    def test_original_and_patched_fixtures_compile(self):
        sources = []
        labels = []
        for k, (name, src, want, patched, head) in enumerate(CASES):
            sources.append(unit(src, head))
            labels.append(name)
            for variant in sorted(patched):
                sources.append(unit(patched[variant], head))
                labels.append('%s:%s' % (name, variant))
        result = compiles_with_rust(sources)
        if result is None:
            self.skipTest('no Rust toolchain in .toolchains')
        if not result[0]:
            self.fail('cargo check failed for modules: %s\n%s' % (', '.join(labels), result[1][-4000:]))

    def test_patched_fixture_compiles_without_importing_regex(self):
        # A file that calls regex::Regex::new has no `use regex::Regex;` line.
        _, _, _, patched, _ = next(c for c in CASES if c[0] == 'regex_qualified_raw')
        result = compiles_with_rust(['\n' + patched['pattern_all']])
        if result is None:
            self.skipTest('no Rust toolchain in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_pack_shape_and_families(self):
        self.assertEqual(rust.LANGUAGE, 'rust')
        self.assertEqual(rust.NAME, 'Rust')
        self.assertEqual(rust.EXTENSIONS, ('.rs',))
        self.assertEqual(rust.FAMILIES, ('regex', 'invariant'))
        self.assertIn('target', rust.SKIP_DIRS)
        self.assertEqual(rust.SPEC.char_literals, True)
        self.assertIn(('/*', '*/', True), rust.SPEC.block_comments)

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('fn f() { let s = "open; }\n', 'fn f() {\n', 'fn f() { /* open\n',
                    'fn f() { let s = r#"open; }\n',
                    'fn f() { /* a /* b */ still open */ } } }\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                rust.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
