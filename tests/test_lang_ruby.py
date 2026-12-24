"""Ruby: what the scanner must find, patch and leave alone.

Every expectation is written by hand: function name, line, family, sorted
variant names and the exact patched text. The compile test builds every fixture
and every patched fixture as a real Ruby file in one invocation of ruby.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import ruby


# name, source, [(function, line, family, sorted variants)], {variant: patched source}
CASES = [
    ('regex_new_member', '''class Validator
  def valid?(code)
    Regexp.new("^[a-z]+$").match?(code)
  end
end
''', [('valid?', 3, 'regex', ['pattern_all'])], {'pattern_all': '''class Validator
GHOST_RX_3_5 = Regexp.new("^[a-z]+$")

  def valid?(code)
    GHOST_RX_3_5.match?(code)
  end
end
'''}),
    ('regex_compile_member', '''module Patterns
  def digits(text)
    rx = Regexp.compile('[0-9]+')
    rx.match(text)
  end
end
''', [('digits', 3, 'regex', ['pattern_all'])], {'pattern_all': '''module Patterns
GHOST_RX_3_10 = Regexp.compile('[0-9]+')

  def digits(text)
    rx = GHOST_RX_3_10
    rx.match(text)
  end
end
'''}),
    ('regex_top_level', '''def check(code)
  Regexp.new('^ok$').match?(code)
end
''', [('check', 2, 'regex', ['pattern_all'])], {'pattern_all': '''GHOST_RX_2_3 = Regexp.new('^ok$')

def check(code)
  GHOST_RX_2_3.match?(code)
end
'''}),
    ('regex_singleton', '''class SelfCheck
  def self.valid(code)
    Regexp.new('^[0-9]+$').match?(code)
  end
end
''', [('valid', 3, 'regex', ['pattern_all'])], {'pattern_all': '''class SelfCheck
GHOST_RX_3_5 = Regexp.new('^[0-9]+$')

  def self.valid(code)
    GHOST_RX_3_5.match?(code)
  end
end
'''}),
    ('regex_two_in_one', '''class Both
  def run(s)
    a = Regexp.new("first")
    b = Regexp.compile('second')
    a.match?(s) || b.match?(s)
  end
end
''', [('run', 3, 'regex', ['pattern_3_9', 'pattern_4_9', 'pattern_all'])], {
        'pattern_all': '''class Both
GHOST_RX_3_9 = Regexp.new("first")

GHOST_RX_4_9 = Regexp.compile('second')

  def run(s)
    a = GHOST_RX_3_9
    b = GHOST_RX_4_9
    a.match?(s) || b.match?(s)
  end
end
''',
        'pattern_3_9': '''class Both
GHOST_RX_3_9 = Regexp.new("first")

GHOST_RX_4_9 = Regexp.compile('second')

  def run(s)
    a = GHOST_RX_3_9
    b = Regexp.compile('second')
    a.match?(s) || b.match?(s)
  end
end
''',
        'pattern_4_9': '''class Both
GHOST_RX_3_9 = Regexp.new("first")

GHOST_RX_4_9 = Regexp.compile('second')

  def run(s)
    a = Regexp.new("first")
    b = GHOST_RX_4_9
    a.match?(s) || b.match?(s)
  end
end
''',
    }),
    ('inv_while_downcase', '''def join(prefix, items)
  out = []
  i = 0
  while i < items.length
    out << prefix.downcase
    out << items[i]
    i += 1
  end
  out
end
''', [('join', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''def join(prefix, items)
  out = []
  i = 0
  _ghost_invariant_4 = prefix.downcase
  while i < items.length
    out << _ghost_invariant_4
    out << items[i]
    i += 1
  end
  out
end
'''}),
    ('inv_until_strip', '''def clean(s, n)
  until n == 0
    puts s.strip
    n -= 1
  end
end
''', [('clean', 2, 'invariant', ['invariant_2'])], {'invariant_2': '''def clean(s, n)
  _ghost_invariant_2 = s.strip
  until n == 0
    puts _ghost_invariant_2
    n -= 1
  end
end
'''}),
    ('inv_for_size', '''def total(label)
  n = 0
  for i in 1..3
    n += label.size
  end
  n
end
''', [('total', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''def total(label)
  n = 0
  _ghost_invariant_3 = label.size
  for i in 1..3
    n += _ghost_invariant_3
  end
  n
end
'''}),
    ('inv_block_param', '''def render(items, n)
  out = []
  items.each do |s|
    while n > 0
      out << s.upcase
      n -= 1
    end
  end
  out
end
''', [('render', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''def render(items, n)
  out = []
  items.each do |s|
    _ghost_invariant_4 = s.upcase
    while n > 0
      out << _ghost_invariant_4
      n -= 1
    end
  end
  out
end
'''}),
    ('inv_lambda_param', '''def run(n)
  f = ->(s) {
    while n > 0
      puts s.chomp
      n -= 1
    end
  }
  f
end
''', [('run', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''def run(n)
  f = ->(s) {
    _ghost_invariant_3 = s.chomp
    while n > 0
      puts _ghost_invariant_3
      n -= 1
    end
  }
  f
end
'''}),
    ('inv_block_top_level', '''items.each do |s|
  n = 0
  while n < 3
    puts s.downcase
    n += 1
  end
end
''', [('module', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''items.each do |s|
  n = 0
  _ghost_invariant_3 = s.downcase
  while n < 3
    puts _ghost_invariant_3
    n += 1
  end
end
'''}),
    ('inv_paren_call', '''def show(s, n)
  while n > 0
    puts s.strip()
    n -= 1
  end
end
''', [('show', 2, 'invariant', ['invariant_2'])], {'invariant_2': '''def show(s, n)
  _ghost_invariant_2 = s.strip()
  while n > 0
    puts _ghost_invariant_2
    n -= 1
  end
end
'''}),
    ('neg_dynamic_arg', '''def f(text, s)
  Regexp.new(text).match?(s)
end
''', [], {}),
    ('neg_two_args', '''def f(s)
  Regexp.new('a', Regexp::IGNORECASE).match?(s)
end
''', [], {}),
    ('neg_interpolated_pattern', '''def f(prefix, s)
  Regexp.new("^#{prefix}$").match?(s)
end
''', [], {}),
    ('neg_heredoc_pattern', '''def f(s)
  Regexp.new(<<~EOS).match?(s)
    abc
  EOS
end
''', [], {}),
    ('neg_qualified_regexp', '''def f(s)
  ::Regexp.new('a').match?(s)
end
''', [], {}),
    ('neg_regexp_literal', '''def f(s)
  /^[a-z]+$/.match?(s)
end
''', [], {}),
    ('neg_nested_def', '''class Outer
  def a(s)
    def b(s)
      Regexp.new('x').match?(s)
    end
    b(s)
  end
end
''', [], {}),
    ('neg_lambda_construct', '''class A
  def run(s)
    fn = ->(x) { Regexp.new('x').match?(x) }
    fn.call(s)
  end
end
''', [], {}),
    ('neg_do_block_construct', '''class A
  def run(items)
    items.each do |x|
      Regexp.new('x').match?(x)
    end
  end
end
''', [], {}),
    ('neg_brace_block_construct', '''class A
  def run(items)
    items.map { |x| Regexp.new('x').match?(x) }
  end
end
''', [], {}),
    ('neg_block_dsl_at_class', '''class Routes
  get Regexp.new('/hello') do
    "hi"
  end
end
''', [], {}),
    ('neg_regexp_already_constant', '''class Hoisted
  Pattern = Regexp.new('x')
  def f(s)
    Pattern.match?(s)
  end
end
''', [], {}),
    ('neg_loop_var', '''def f(items)
  out = []
  for s in items
    out << s.strip
  end
  out
end
''', [], {}),
    ('neg_written_before', '''def f(s, n)
  s = s + "!"
  while n > 0
    puts s.strip
    n -= 1
  end
end
''', [], {}),
    ('neg_written_after', '''def f(s, n)
  while n > 0
    puts s.strip
    n -= 1
  end
  s = "x"
end
''', [], {}),
    ('neg_passed_to_call', '''def f(s, n)
  puts(s)
  while n > 0
    puts s.strip
    n -= 1
  end
end
''', [], {}),
    ('neg_unproved_receiver', '''def f(n)
  while n > 0
    puts record.strip
    n -= 1
  end
end
''', [], {}),
    ('neg_index_receiver', '''def f(items, n)
  out = []
  i = 0
  while i < n
    out << items[i].strip
    i += 1
  end
  out
end
''', [], {}),
    ('neg_each_block_not_loop', '''def f(items)
  items.each do |s|
    puts s.strip
  end
end
''', [], {}),
    ('neg_map_block_not_loop', '''def f(items)
  items.map { |s| s.upcase }
end
''', [], {}),
    ('neg_file_defines_pure', '''def strip(s)
  s
end
def f(s, n)
  while n > 0
    puts s.strip
    n -= 1
  end
end
''', [], {}),
    ('neg_empty_loop', '''def f(s)
  n = 0
  while n < 3
  end
end
''', [], {}),
    ('neg_header_only', '''def f(s, n)
  while s.length > n
    n += 1
  end
end
''', [], {}),
    ('neg_modifier_while', '''def f(s, n)
  puts s.strip while n < 3
end
''', [], {}),
    ('neg_bang_method', '''def f(s, n)
  while n > 0
    s.upcase!
    n -= 1
  end
end
''', [], {}),
    ('neg_ivar_receiver', '''def f(n)
  while n > 0
    puts @s.strip
    n -= 1
  end
end
''', [], {}),
    ('neg_append_receiver', '''def f(x, n)
  out = []
  while n > 0
    out << x
    puts out.length
    n -= 1
  end
end
''', [], {}),
    ('neg_nested_def_outer_param', '''def outer(s, n)
  def inner
    while n > 0
      puts s.strip
      n -= 1
    end
  end
  inner
end
''', [], {}),
    ('neg_shadowed_block_param', '''def f(items, n)
  s = "outer"
  items.each do |s|
    while n > 0
      puts s.strip
      n -= 1
    end
  end
end
''', [], {}),
    ('neg_already_hoisted_name', '''def f(s, n)
  _ghost_invariant_3 = s.strip
  while n > 0
    puts _ghost_invariant_3
    n -= 1
  end
end
''', [], {}),
]


def toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return None


def compiles_with_ruby(sources):
    """sources: {file name: Ruby source}. Returns None without ruby in .toolchains."""
    root = toolchains()
    if root is None:
        return None
    hits = sorted(root.glob('ruby*/rubyinstaller-*/bin/ruby.exe')) + sorted(root.glob('ruby*/**/bin/ruby.exe'))
    if not hits:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        paths = []
        for name, text in sources.items():
            path = base / (name + '.rb')
            path.write_text(text, encoding='utf8', newline='')
            paths.append(str(path))
        try:
            r = subprocess.run(
                [str(hits[0]), '-e',
                 'ARGV.each { |f| RubyVM::InstructionSequence.compile_file(f) }', *sorted(paths)],
                capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


class Ruby(unittest.TestCase):
    def test_pack_shape(self):
        self.assertEqual(ruby.LANGUAGE, 'ruby')
        self.assertEqual(ruby.NAME, 'Ruby')
        self.assertEqual(ruby.EXTENSIONS, ('.rb',))
        self.assertEqual(ruby.FAMILIES, ('regex', 'invariant'))

    def test_regex_reason_mentions_sharing_startup_and_load_time_error(self):
        reason = ruby.CONFIG.constructs[0].reason
        self.assertIn('keeps no state between matches', reason)
        self.assertIn('start-up cost', reason)
        self.assertIn('invalid pattern', reason)
        self.assertIn('class loads', reason)

    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = ruby.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_patched_positive_sources_report_nothing_again(self):
        for name, src, want, patched in CASES:
            if not want:
                continue
            for variant, text in patched.items():
                if len(patched) > 1 and variant != 'pattern_all':
                    # A partial preview leaves the other call in place on purpose.
                    continue
                with self.subTest(name=name, variant=variant):
                    self.assertEqual(ruby.discover(text), [])

    def test_original_and_patched_fixtures_compile(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['F%d' % k] = src
            for variant, text in patched.items():
                sources['F%d%s' % (k, variant.replace('_', ''))] = text
        result = compiles_with_ruby(sources)
        if result is None:
            self.skipTest('no ruby in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('def f\n  "open\n', "def f\n  'open\n", 'def f\n  `open\n',
                    'x = /open\n', 'x = <<~EOS\nhello\n', '=begin\ncomment\n',
                    'x = %w(a b\n', 'x = "a #{foo"\n',
                    'def f(\nend\n', 'class A\n', 'def f\n  if x\nend\n',
                    'x = 1\nend\n', 'x = 1\n)\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                ruby.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
