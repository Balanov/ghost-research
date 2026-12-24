"""The end-keyword engine's own options, exercised on a small made-up language.

Nothing here is a real language: the point is the engine contract that the
language packs rely on - keyword blocks with `then`/`do` headers and a paired
`until`, definitions with names, parameters and bodies, function-scope,
member and top-level declarations, variants and the safety rules.
"""
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.c_like import C_OPERATORS
from ghostscan.core import LexError, Site, Spec, StructureError
from ghostscan.end_like import Block, Construct, Lang, Pure, make

KEYWORDS = frozenset('''function local class if then elseif else end while do for in repeat until
return true false nil'''.split())

SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', False),), name_start='_', name_part='_',
            operators=C_OPERATORS)

BLOCKS = (
    Block('function', kind='function'),
    Block('class', kind='type'),
    Block('if', kind='block', header=('then',), reopen=('elseif',), continuations=('elseif', 'else')),
    Block('while', kind='loop', header=('do',)),
    Block('for', kind='loop', header=('do',)),
    Block('do', kind='block'),
    Block('repeat', kind='loop', closer='until'),
)


def rx_rule(tail=('.', 'unwrap'), scope='member'):
    return Construct('regex', 'pattern', (('Rx', '.', 'new'),),
                     'static const Rx {alias} = {callee}({args}){tail};',
                     'Build the same Rx once.',
                     decl_top='const Rx {alias} = {callee}({args}){tail};',
                     local_decl='local {alias} = {callee}({args}){tail};',
                     scope=scope, tail=tail, tail_paren=True)


RX = rx_rule()
RX_FUNCTION = rx_rule(scope='function')
RX_EXPECT = rx_rule(tail=('.', 'expect'))
RX_MATCH = Construct('regex', 'pattern', ((None, '.', 'matches'),),
                     'static const Rx {alias} = Rx.new({arg0});',
                     'Match once.',
                     decl_top='const Rx {alias} = Rx.new({arg0});',
                     local_decl='local {alias} = Rx.new({arg0});',
                     arg_counts=(1,), arg=0, receiver_type='String',
                     usage='{alias}.matches({recv})')


def toy(**kw):
    base = dict(code='toy', name='Toy', extensions=('.toy',), spec=SPEC, keywords=KEYWORDS,
                blocks=BLOCKS, function_keywords=('function',), function_prefixes=('local',),
                function_name_ops=('.', ':'), type_keywords=frozenset({'class'}),
                for_keywords=('for',), for_in_words=('in',), decl_keywords=('local',),
                param_style='plain', asi=True,
                statement_boundary_words=frozenset({'end', 'then', 'do', 'else', 'repeat'}),
                literal_keywords=frozenset({'true', 'false', 'nil'}),
                assign_ops=frozenset({'='}), multi_assign=False,
                mutation_via_call=True, qualifiers=('.', ':'), call_quals=('.',),
                constructs=(RX,),
                pure=Pure(methods=frozenset({'len'}),
                          functions=((None, 'abs', 1, 1, 'const int {alias} = {expr};'),
                                     ('Math', 'sqrt', 1, 1, 'const double {alias} = {expr};'))),
                inv_decl='const auto {alias} = {expr};')
    base.update(kw)
    return make(Lang(**base))


def invariants_only(**kw):
    return toy(constructs=(), **kw)


def found(pack, src):
    return [(s.name, s.line, s.family, sorted(s.variants)) for s in pack.discover(src)]


class Structure(unittest.TestCase):
    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('function f()\n', 'end\n', 'if x then\n', 'if x\n  x = 1\nend\n',
                    'while x\n  x = 1\nend\n', 'for i = 1, 3 do\n', 'else\n', 'elseif x then\n',
                    'until x\n', 'repeat\n  x = 1\nend\n', 'function f() end end\n',
                    'class C\n  function m()\nend\n', 'function f(\nend\n',
                    'function f()\n  local s = "open\nend\n',
                    'function f()\n  local t = {1, 2\nend\n',
                    'function f()\n  local t = {1, 2}}\nend\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                toy().discover(src)

    def test_valid_nesting_and_newlines_before_headers(self):
        src = ('function f(n)\n'
               '    local total = 0\n'
               '    if n > 0\n'
               '    then\n'
               '        while n > 0\n'
               '        do\n'
               '            repeat\n'
               '                total = total + 1\n'
               '            until total > 2\n'
               '            n = n - 1\n'
               '        end\n'
               '    elseif n == 0 then\n'
               '        total = 1\n'
               '    else\n'
               '        total = -1\n'
               '    end\n'
               '    return total\n'
               'end\n')
        self.assertEqual(found(invariants_only(), src), [])


class Constructs(unittest.TestCase):
    def test_top_level_declaration(self):
        src = ('function make(n)\n'
               '    local r = Rx.new("a+").unwrap()\n'
               '    return r\n'
               'end\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                         [('make', 2, 'regex', ['pattern_all'])])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'const Rx _ghost_rx_2_15 = Rx.new("a+").unwrap();\n\n'
                         'function make(n)\n'
                         '    local r = _ghost_rx_2_15\n'
                         '    return r\n'
                         'end\n')

    def test_member_of_a_type_body(self):
        src = ('class Box\n'
               '    function size(n)\n'
               '        local r = Rx.new("a+").unwrap()\n'
               '        return r\n'
               '    end\n'
               'end\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('size', 3)])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'class Box\n'
                         'static const Rx _ghost_rx_3_19 = Rx.new("a+").unwrap();\n\n'
                         '    function size(n)\n'
                         '        local r = _ghost_rx_3_19\n'
                         '        return r\n'
                         '    end\n'
                         'end\n')

    def test_local_function_uses_the_local_template(self):
        src = ('function outer(n)\n'
               '    function inner()\n'
               '        local r = Rx.new("a+").unwrap()\n'
               '        return r\n'
               '    end\n'
               '    return inner\n'
               'end\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('inner', 3)])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'function outer(n)\n'
                         'local _ghost_rx_3_19 = Rx.new("a+").unwrap();\n\n'
                         '    function inner()\n'
                         '        local r = _ghost_rx_3_19\n'
                         '        return r\n'
                         '    end\n'
                         '    return inner\n'
                         'end\n')

    def test_function_scope_declaration_goes_inside_the_body(self):
        src = ('function make(n)\n'
               '    local r = Rx.new("a+").unwrap()\n'
               '    return r\n'
               'end\n')
        sites = toy(constructs=(RX_FUNCTION,)).discover(src)
        self.assertEqual(sites[0].variants['pattern_all'],
                         'function make(n)\n'
                         '    static const Rx _ghost_rx_2_15 = Rx.new("a+").unwrap();\n'
                         '    local r = _ghost_rx_2_15\n'
                         '    return r\n'
                         'end\n')

    def test_variants_all_and_per_call(self):
        src = ('function pair(n)\n'
               '    local a = Rx.new("a+").unwrap()\n'
               '    local b = Rx.new("b+").unwrap()\n'
               '    return a, b\n'
               'end\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line, sorted(s.variants)) for s in sites],
                         [('pair', 2, ['pattern_2_15', 'pattern_3_15', 'pattern_all'])])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'const Rx _ghost_rx_2_15 = Rx.new("a+").unwrap();\n\n'
                         'const Rx _ghost_rx_3_15 = Rx.new("b+").unwrap();\n\n'
                         'function pair(n)\n'
                         '    local a = _ghost_rx_2_15\n'
                         '    local b = _ghost_rx_3_15\n'
                         '    return a, b\n'
                         'end\n')
        self.assertEqual(sites[0].variants['pattern_2_15'],
                         'const Rx _ghost_rx_2_15 = Rx.new("a+").unwrap();\n\n'
                         'const Rx _ghost_rx_3_15 = Rx.new("b+").unwrap();\n\n'
                         'function pair(n)\n'
                         '    local a = _ghost_rx_2_15\n'
                         '    local b = Rx.new("b+").unwrap()\n'
                         '    return a, b\n'
                         'end\n')

    def test_tail_with_a_parenthesised_group_belongs_to_the_call(self):
        src = ('function make()\n'
               '    return Rx.new("a+").expect("bad")\n'
               'end\n')
        sites = toy(constructs=(RX, RX_EXPECT)).discover(src)
        self.assertEqual(len(sites), 1)
        self.assertEqual(sites[0].variants['pattern_all'],
                         'const Rx _ghost_rx_2_12 = Rx.new("a+").expect("bad");\n\n'
                         'function make()\n'
                         '    return _ghost_rx_2_12\n'
                         'end\n')

    def test_fixed_tail_ignores_other_tails(self):
        src = ('function make()\n'
               '    return Rx.new("a+").expect("bad")\n'
               'end\n')
        self.assertEqual(found(toy(constructs=(RX,)), src), [])

    def test_bare_call_is_not_matched_by_a_tail_rule(self):
        src = ('function make()\n'
               '    return Rx.new("a+")\n'
               'end\n')
        self.assertEqual(found(toy(constructs=(RX, RX_EXPECT)), src), [])

    def test_alias_templates(self):
        src = ('function make()\n'
               '    return Rx.new("a+").unwrap()\n'
               'end\n')
        lower = toy(alias='_GHOST_{kind}_{line}_{col}').discover(src)[0]
        self.assertIn('const Rx _GHOST_rx_2_12 = Rx.new("a+").unwrap();',
                      lower.variants['pattern_all'])
        upper = toy(alias='GHOST_{KIND}_{line}_{col}').discover(src)[0]
        self.assertIn('const Rx GHOST_RX_2_12 = Rx.new("a+").unwrap();',
                      upper.variants['pattern_all'])

    def test_patched_source_is_not_reported_again(self):
        src = ('function make(n)\n'
               '    local r = Rx.new("a+").unwrap()\n'
               '    return r\n'
               'end\n')
        pack = toy()
        patched = pack.discover(src)[0].variants['pattern_all']
        self.assertEqual(found(pack, patched), [])
        inside = toy(constructs=(RX_FUNCTION,))
        patched = inside.discover(src)[0].variants['pattern_all']
        self.assertEqual(found(inside, patched), [])

    def test_construct_in_an_anonymous_function_is_its_own_site(self):
        src = ('function outer(n)\n'
               '    return use(function()\n'
               '        return Rx.new("a+").unwrap()\n'
               '    end)\n'
               'end\n')
        sites = toy(constructs=(RX_FUNCTION,)).discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('anonymous', 3)])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'function outer(n)\n'
                         '    return use(function()\n'
                         '        static const Rx _ghost_rx_3_16 = Rx.new("a+").unwrap();\n'
                         '        return _ghost_rx_3_16\n'
                         '    end)\n'
                         'end\n')

    def test_assigned_function_uses_its_binding_name(self):
        src = ('local f = function(n)\n'
               '    return Rx.new("a+").unwrap()\n'
               'end\n')
        sites = toy(constructs=(RX_FUNCTION,)).discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('f', 2)])
        src = ('class Box\n'
               '    draw = function(n)\n'
               '        return Rx.new("a+").unwrap()\n'
               '    end\n'
               'end\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('draw', 3)])

    def test_receiver_type_must_be_proved(self):
        pack = toy(constructs=(RX_MATCH,), param_style='type_first')
        good = ('function check(String s)\n'
                '    return s.matches("a")\n'
                'end\n')
        sites = pack.discover(good)
        self.assertEqual([(s.name, s.line, sorted(s.variants)) for s in sites],
                         [('check', 2, ['pattern_all'])])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'const Rx _ghost_rx_2_12 = Rx.new("a");\n\n'
                         'function check(String s)\n'
                         '    return _ghost_rx_2_12.matches(s)\n'
                         'end\n')
        other = ('function check(Other s)\n'
                 '    return s.matches("a")\n'
                 'end\n')
        self.assertEqual(found(pack, other), [])

    def test_dynamic_argument_is_not_a_construct(self):
        src = ('function make(pat)\n'
               '    return Rx.new(pat).unwrap()\n'
               'end\n')
        self.assertEqual(found(toy(), src), [])


class Invariants(unittest.TestCase):
    def test_each_pure_declaration_template(self):
        pack = invariants_only()
        cases = (
            ('abs(n)', 'const int _ghost_invariant_3 = abs(n);'),
            ('Math.sqrt(n)', 'const double _ghost_invariant_3 = Math.sqrt(n);'),
            ('xs.len()', 'const auto _ghost_invariant_3 = xs.len();'),
        )
        for call, decl in cases:
            with self.subTest(call=call):
                src = ('function total(n, xs)\n'
                       '    local s = 0\n'
                       '    for i = 1, n do\n'
                       '        s = s + %s\n'
                       '    end\n'
                       '    return s\n'
                       'end\n' % call)
                sites = pack.discover(src)
                self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                                 [('total', 3, 'invariant', ['invariant_3'])])
                self.assertEqual(sites[0].variants['invariant_3'],
                                 'function total(n, xs)\n'
                                 '    local s = 0\n'
                                 '    %s\n'
                                 '    for i = 1, n do\n'
                                 '        s = s + _ghost_invariant_3\n'
                                 '    end\n'
                                 '    return s\n'
                                 'end\n' % decl)

    def test_unstable_names_stay_out(self):
        pack = invariants_only()
        written = ('function total(n)\n'
                   '    local s = 0\n'
                   '    for i = 1, n do\n'
                   '        s = s + abs(n)\n'
                   '        n = i\n'
                   '    end\n'
                   '    return s\n'
                   'end\n')
        self.assertEqual(found(pack, written), [])
        passed = ('function total(n)\n'
                  '    local s = 0\n'
                  '    for i = 1, n do\n'
                  '        s = s + abs(n)\n'
                  '        use(n)\n'
                  '    end\n'
                  '    return s\n'
                  'end\n')
        self.assertEqual(found(pack, passed), [])
        receiver = ('function total(n)\n'
                    '    local s = 0\n'
                    '    for i = 1, n do\n'
                    '        s = s + xs.len()\n'
                    '    end\n'
                    '    return s\n'
                    'end\n')
        self.assertEqual(found(pack, receiver), [])

    def test_loop_variable_and_later_declaration_stay_out(self):
        pack = invariants_only()
        loopvar = ('function total(xs)\n'
                   '    local s = 0\n'
                   '    for i = 1, 4 do\n'
                   '        s = s + abs(i)\n'
                   '    end\n'
                   '    return s\n'
                   'end\n')
        self.assertEqual(found(pack, loopvar), [])
        later = ('function total()\n'
                 '    local s = 0\n'
                 '    for i = 1, 4 do\n'
                 '        s = s + abs(n)\n'
                 '    end\n'
                 '    local n = 1\n'
                 '    return s\n'
                 'end\n')
        self.assertEqual(found(pack, later), [])

    def test_a_name_the_file_defines_is_not_the_library_one(self):
        pack = invariants_only()
        own = ('function abs(x)\n'
               '    return x\n'
               'end\n'
               'function total(n)\n'
               '    local s = 0\n'
               '    for i = 1, n do\n'
               '        s = s + abs(n)\n'
               '    end\n'
               '    return s\n'
               'end\n')
        self.assertEqual(found(pack, own), [])
        shadow = ('class Math\n'
                  '    function sqrt(x)\n'
                  '        return x\n'
                  '    end\n'
                  'end\n'
                  'function total(n)\n'
                  '    local s = 0\n'
                  '    for i = 1, n do\n'
                  '        s = s + Math.sqrt(n)\n'
                  '    end\n'
                  '    return s\n'
                  'end\n')
        self.assertEqual(found(pack, shadow), [])

    def test_loop_conditions_and_empty_loops_are_not_scanned(self):
        pack = invariants_only()
        while_header = ('function total(n)\n'
                        '    local s = 0\n'
                        '    while abs(n) > 0 do\n'
                        '        s = s + 1\n'
                        '    end\n'
                        '    return s\n'
                        'end\n')
        self.assertEqual(found(pack, while_header), [])
        until_cond = ('function total(n)\n'
                      '    local s = 0\n'
                      '    repeat\n'
                      '        s = s + 1\n'
                      '    until abs(n) > 5\n'
                      '    return s\n'
                      'end\n')
        self.assertEqual(found(pack, until_cond), [])
        empty = ('function total(n)\n'
                 '    for i = 1, n do\n'
                 '    end\n'
                 'end\n')
        self.assertEqual(found(pack, empty), [])

    def test_already_hoisted_name_collision(self):
        src = ('function total(n)\n'
               '    local s = 0\n'
               '    local _ghost_invariant_4 = abs(n)\n'
               '    for i = 1, n do\n'
               '        s = s + abs(n)\n'
               '    end\n'
               '    return s\n'
               'end\n')
        self.assertEqual(found(invariants_only(), src), [])

    def test_patched_source_reports_nothing_again(self):
        src = ('function total(n)\n'
               '    local s = 0\n'
               '    for i = 1, n do\n'
               '        s = s + abs(n)\n'
               '    end\n'
               '    return s\n'
               'end\n')
        pack = invariants_only()
        patched = pack.discover(src)[0].variants['invariant_3']
        self.assertEqual(found(pack, patched), [])

    def test_lexical_scope_option(self):
        other = ('function setup(n)\n'
                 '    return n\n'
                 'end\n'
                 'function work()\n'
                 '    local s = 0\n'
                 '    for i = 1, 4 do\n'
                 '        s = s + abs(n)\n'
                 '    end\n'
                 '    return s\n'
                 'end\n')
        self.assertEqual(len(invariants_only().discover(other)), 1)
        self.assertEqual(found(invariants_only(stable_lexical=True), other), [])
        top = ('local n = 3\n'
               'function work()\n'
               '    local s = 0\n'
               '    for i = 1, 4 do\n'
               '        s = s + abs(n)\n'
               '    end\n'
               '    return s\n'
               'end\n')
        self.assertEqual(found(invariants_only(stable_lexical=True), top),
                         [('work', 4, 'invariant', ['invariant_4'])])

    def test_prepare_replaces_the_configuration_per_file(self):
        base = invariants_only().CONFIG

        def prepare(src):
            if 'hide' not in src:
                return base
            return replace(base, pure=Pure(
                methods=frozenset(),
                functions=tuple(f for f in base.pure.functions if f[1] != 'abs')))

        pack = make(base, prepare=prepare)
        plain = ('function total(n)\n'
                 '    local s = 0\n'
                 '    for i = 1, n do\n'
                 '        s = s + abs(n)\n'
                 '    end\n'
                 '    return s\n'
                 'end\n')
        self.assertEqual(len(pack.discover(plain)), 1)
        self.assertEqual(pack.discover(plain.replace('total', 'hide')), [])

    def test_extra_hook_adds_sites(self):
        def extra(tk, info, cfg):
            out = []
            for lp in info.loops:
                line = tk.sig[lp['start']].line
                out.append(Site('mark', line, 'mark', 'reason', {'mark_%d' % line: tk.src}))
            return out

        pack = make(invariants_only().CONFIG, extra=extra)
        src = ('function total(n)\n'
               '    for i = 1, n do\n'
               '        use(i)\n'
               '    end\n'
               'end\n')
        self.assertEqual(found(pack, src), [('mark', 2, 'mark', ['mark_2'])])
        self.assertEqual(found(invariants_only(), src), [])

    def test_pack_shape_and_families(self):
        pack = toy()
        self.assertEqual((pack.LANGUAGE, pack.NAME, pack.EXTENSIONS), ('toy', 'Toy', ('.toy',)))
        self.assertEqual(pack.FAMILIES, ('regex', 'invariant'))
        self.assertEqual(invariants_only().FAMILIES, ('invariant',))
        self.assertEqual(toy(constructs=(), pure=None).FAMILIES, ())


if __name__ == '__main__':
    unittest.main(verbosity=2)
