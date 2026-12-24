"""The brace engine's own options, exercised on a small made-up language.

Nothing here is a real language: the point is the engine contract that the
language packs rely on - definitions written as `type name(params) { body }`,
a per-function declaration for a hoisted invariant, the alias template and a
call tail that ends in a parenthesised group.
"""
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.c_like import C_OPERATORS, Construct, Lang, Pure, make
from ghostscan.core import Site, Spec

KEYWORDS = frozenset('''bool break class const continue do else false for if int new return static
struct true void while'''.split())

SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', False),), char_literals=True,
            name_start='_', name_part='_', operators=C_OPERATORS)

RX = Construct('regex', 'pattern', (('Rx', '::', 'new'),),
               'static const Rx {alias} = {callee}({args}){tail};',
               'Build the same Rx once.', scope='function', tail=('.', 'unwrap'), tail_paren=True)
RX_EXPECT = Construct('regex', 'pattern', (('Rx', '::', 'new'),),
                      'static const Rx {alias} = {callee}({args}){tail};',
                      'Build the same Rx once.', scope='function', tail=('.', 'expect'), tail_paren=True)


def toy(**kw):
    base = dict(code='toy', name='Toy', extensions=('.toy',), spec=SPEC, keywords=KEYWORDS,
                typed_functions=True, typed_decls=True, param_style='type_first',
                type_words=frozenset({'int', 'bool', 'void'}),
                mutation_via_call=True, member_write_unstable=True, address_of=True,
                constructs=(RX,), pure=Pure(
                    methods=frozenset({'len'}),
                    functions=((None, 'abs', 1, 1, 'const int {alias} = {expr};'),
                               ('Math', 'sqrt', 1, 1, 'const double {alias} = {expr};'))),
                inv_decl='const auto {alias} = {expr};')
    base.update(kw)
    return make(Lang(**base))


def found(pack, src):
    return [(s.name, s.line, s.family, sorted(s.variants)) for s in pack.discover(src)]


class TypedFunctions(unittest.TestCase):
    def test_free_function_owns_its_body(self):
        src = 'static Rx make(int n) {\n    int r = Rx::new("a+").unwrap();\n    return r;\n}\n'
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                         [('make', 2, 'regex', ['pattern_all'])])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'static Rx make(int n) {\n'
                         '    static const Rx _ghost_rx_2_13 = Rx::new("a+").unwrap();\n'
                         '    int r = _ghost_rx_2_13;\n'
                         '    return r;\n}\n')

    def test_method_of_a_type_body(self):
        src = ('class Box {\n'
               '    int size(int n) {\n'
               '        int r = Rx::new("a+").unwrap();\n'
               '        return r;\n'
               '    }\n'
               '}\n')
        sites = toy().discover(src)
        self.assertEqual([(s.name, s.line) for s in sites], [('size', 3)])
        self.assertIn('    int size(int n) {\n        static const Rx _ghost_rx_3_17',
                      sites[0].variants['pattern_all'])

    def test_call_followed_by_a_colon_is_not_a_definition(self):
        src = ('int pick(bool c) {\n'
               '    int r = c ? g(1) : {Rx::new("a+").unwrap()};\n'
               '    return r;\n'
               '}\n')
        self.assertEqual(found(toy(), src), [('pick', 2, 'regex', ['pattern_all'])])

    def test_loop_header_may_declare_its_variable(self):
        src = ('int total(int n, int xs) {\n'
               '    int s = 0;\n'
               '    foreach my x (xs) {\n'
               '        s += abs(n) + x;\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(toy(), src), [])
        pack = toy(foreach=('foreach',), loop_skip_decl=frozenset({'my'}))
        self.assertEqual(found(pack, src), [('total', 3, 'invariant', ['invariant_3'])])

    def test_body_brace_must_share_the_header_line_when_asked(self):
        src = 'Rx make(int n)\n{\n    return Rx::new("a+").unwrap();\n}\n'
        self.assertEqual(found(toy(), src), [('make', 3, 'regex', ['pattern_all'])])
        self.assertEqual(found(toy(brace_same_line=True), src), [])
        same = 'Rx make(int n) {\n    return Rx::new("a+").unwrap();\n}\n'
        self.assertEqual(found(toy(brace_same_line=True), same), [('make', 2, 'regex', ['pattern_all'])])

    def test_typed_definition_may_require_a_type_before_the_name(self):
        bare = 'class Box {\n    make() {\n        return Rx::new("a+").unwrap();\n    }\n}\n'
        typed = 'class Box {\n    static Rx make() {\n        return Rx::new("a+").unwrap();\n    }\n}\n'
        self.assertEqual(found(toy(), bare), [('make', 3, 'regex', ['pattern_all'])])
        self.assertEqual(found(toy(typed_need_type=True), bare), [])
        self.assertEqual(found(toy(typed_need_type=True), typed), [('make', 3, 'regex', ['pattern_all'])])

    def test_control_headers_are_not_definitions(self):
        src = ('int f(int x) {\n'
               '    if (g(x)) {\n'
               '        return 1;\n'
               '    }\n'
               '    while (h(x)) {\n'
               '        x++;\n'
               '    }\n'
               '    return 0;\n'
               '}\n')
        pack = toy(pure=None)
        self.assertEqual(pack.FAMILIES, ('regex',))
        self.assertEqual(found(pack, src), [])

    def test_keyword_and_typed_detection_never_double_a_body(self):
        src = 'int make(int n) {\n    int r = Rx::new("a+").unwrap();\n    return r;\n}\n'
        pack = toy(function_keywords=('int',))
        self.assertEqual(len(pack.discover(src)), 1)


class Tails(unittest.TestCase):
    def test_tail_with_a_parenthesised_group_belongs_to_the_call(self):
        src = 'Rx make() {\n    return Rx::new("a+").expect("bad pattern");\n}\n'
        sites = toy(constructs=(RX, RX_EXPECT)).discover(src)
        self.assertEqual(len(sites), 1)
        self.assertEqual(sites[0].variants['pattern_all'],
                         'Rx make() {\n'
                         '    static const Rx _ghost_rx_2_12 = Rx::new("a+").expect("bad pattern");\n'
                         '    return _ghost_rx_2_12;\n}\n')

    def test_fixed_tail_without_a_group_ignores_other_tails(self):
        src = 'Rx make() {\n    return Rx::new("a+").expect("bad pattern");\n}\n'
        self.assertEqual(found(toy(constructs=(RX,)), src), [])

    def test_lookahead_after_the_call(self):
        rule = Construct('regex', 'pattern', (('Rx', '::', 'new'),),
                         'static const Rx {alias} = {callee}({args}){tail};',
                         'Build the same Rx once.', scope='function', tail=('.', 'unwrap'), tail_paren=True,
                         after=('.', None), after_paren=True)
        pack = toy(constructs=(rule,))
        called = 'Rx make() {\n    return Rx::new("a+").unwrap().test(code);\n}\n'
        sites = pack.discover(called)
        self.assertEqual(len(sites), 1)
        self.assertEqual(sites[0].variants['pattern_all'],
                         'Rx make() {\n'
                         '    static const Rx _ghost_rx_2_12 = Rx::new("a+").unwrap();\n'
                         '    return _ghost_rx_2_12.test(code);\n}\n')
        for other in ('Rx make() {\n    return Rx::new("a+").unwrap();\n}\n',
                      'Rx make() {\n    return Rx::new("a+").unwrap() + 1;\n}\n',
                      'Rx make() {\n    return Rx::new("a+").unwrap().field;\n}\n'):
            with self.subTest(other=other):
                self.assertEqual(found(pack, other), [])

    def test_bare_call_is_not_matched_by_a_tail_rule(self):
        src = 'Rx make() {\n    return Rx::new("a+");\n}\n'
        self.assertEqual(found(toy(constructs=(RX, RX_EXPECT)), src), [])


class Alias(unittest.TestCase):
    def test_template_replaces_the_default_name(self):
        src = 'Rx make() {\n    return Rx::new("a+").unwrap();\n}\n'
        sites = toy(alias='_GHOST_{kind}_{line}_{col}').discover(src)
        self.assertIn('static const Rx _GHOST_rx_2_12 = Rx::new("a+").unwrap();',
                      sites[0].variants['pattern_all'])

    def test_a_patched_source_is_not_reported_again(self):
        src = 'Rx make() {\n    return Rx::new("a+").unwrap();\n}\n'
        pack = toy()
        patched = pack.discover(src)[0].variants['pattern_all']
        self.assertEqual(found(pack, patched), [])


class PerFunctionDeclaration(unittest.TestCase):
    def test_each_function_declares_its_own_type(self):
        pack = toy()
        for call, decl in (('abs(n)', 'const int'), ('Math.sqrt(n)', 'const double'), ('xs.len()', 'const auto')):
            with self.subTest(call=call):
                src = ('int total(int n, int xs) {\n'
                       '    int s = 0;\n'
                       '    for (int i = 0; i < n; i++) {\n'
                       '        s += %s;\n'
                       '    }\n'
                       '    return s;\n'
                       '}\n' % call)
                sites = pack.discover(src)
                self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                                 [('total', 3, 'invariant', ['invariant_3'])])
                self.assertEqual(sites[0].variants['invariant_3'],
                                 'int total(int n, int xs) {\n'
                                 '    int s = 0;\n'
                                 '    %s _ghost_invariant_3 = %s;\n'
                                 '    for (int i = 0; i < n; i++) {\n'
                                 '        s += _ghost_invariant_3;\n'
                                 '    }\n'
                                 '    return s;\n'
                                 '}\n' % (decl, call))

    def test_unstable_names_stay_out(self):
        pack = toy()
        written = ('int total(int n, int xs) {\n'
                   '    int s = 0;\n'
                   '    for (int i = 0; i < n; i++) {\n'
                   '        s += abs(n);\n'
                   '        n = i;\n'
                   '    }\n'
                   '    return s;\n'
                   '}\n')
        self.assertEqual(found(pack, written), [])
        passed = ('int total(int n, int xs) {\n'
                  '    int s = 0;\n'
                  '    for (int i = 0; i < n; i++) {\n'
                  '        s += abs(n);\n'
                  '        use(n);\n'
                  '    }\n'
                  '    return s;\n'
                  '}\n')
        self.assertEqual(found(pack, passed), [])
        addressed = ('int total(int n, int xs) {\n'
                     '    int s = 0;\n'
                     '    for (int i = 0; i < n; i++) {\n'
                     '        s += abs(n);\n'
                     '        use(&n);\n'
                     '    }\n'
                     '    return s;\n'
                     '}\n')
        self.assertEqual(found(pack, addressed), [])


class PerFileOptions(unittest.TestCase):
    def test_upper_case_kind_in_the_alias(self):
        src = 'Rx make() {\n    return Rx::new("a+").unwrap();\n}\n'
        sites = toy(alias='GHOST_{KIND}_{line}_{col}').discover(src)
        self.assertIn('static const Rx GHOST_RX_2_12 = Rx::new("a+").unwrap();',
                      sites[0].variants['pattern_all'])

    def test_macro_like_call_makes_its_arguments_risky(self):
        src = ('int total(int n) {\n'
               '    int s = 0;\n'
               '    for (int i = 0; i < n; i++) {\n'
               '        s += abs(n);\n'
               '        show!(n);\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(toy(bang_calls=False), src), [('total', 3, 'invariant', ['invariant_3'])])
        self.assertEqual(found(toy(bang_calls=True), src), [])

    def test_a_name_the_file_defines_is_not_the_library_one(self):
        own = ('int abs(int x) {\n'
               '    return x;\n'
               '}\n'
               'int total(int n) {\n'
               '    int s = 0;\n'
               '    for (int i = 0; i < n; i++) {\n'
               '        s += abs(n);\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(toy(), own), [])
        shadow = ('class Math {\n'
                  '    static double sqrt(double x) {\n'
                  '        return x;\n'
                  '    }\n'
                  '}\n'
                  'int total(int n) {\n'
                  '    int s = 0;\n'
                  '    for (int i = 0; i < n; i++) {\n'
                  '        s += Math.sqrt(n);\n'
                  '    }\n'
                  '    return s;\n'
                  '}\n')
        self.assertEqual(found(toy(), shadow), [])

    def test_prepare_replaces_the_configuration_per_file(self):
        base = toy().CONFIG

        def prepare(src):
            if 'hide' not in src:
                return base
            return replace(base, pure=Pure(
                methods=frozenset(),
                functions=tuple(f for f in base.pure.functions if f[1] != 'abs')))

        pack = make(base, prepare=prepare)
        plain = ('int total(int n) {\n'
                 '    int s = 0;\n'
                 '    for (int i = 0; i < n; i++) {\n'
                 '        s += abs(n);\n'
                 '    }\n'
                 '    return s;\n'
                 '}\n')
        self.assertEqual(len(pack.discover(plain)), 1)
        self.assertEqual(pack.discover(plain.replace('total', 'hide')), [])

    def test_file_scope_declaration_goes_after_the_header(self):
        rule = Construct('regex', 'pattern', (('Rx', '::', 'new'),), 'const Rx {alias} = {callee}({args});',
                         'Build the same Rx once.', decl_top='const Rx {alias} = {callee}({args});')
        pack = toy(constructs=(rule,), pure=None, header_keywords=frozenset({'package', 'import'}))
        for head in ('package demo;\nimport a.b;\n\n', 'package demo\nimport a.b\nimport a.*\n\n'):
            with self.subTest(head=head):
                src = head + 'Rx make() {\n    return Rx::new("a+");\n}\n'
                sites = pack.discover(src)
                self.assertEqual(len(sites), 1)
                line = head.count('\n') + 2
                alias = '_ghost_rx_%d_12' % line
                self.assertEqual(sites[0].variants['pattern_all'],
                                 head + 'const Rx %s = Rx::new("a+");\n\n' % alias
                                 + 'Rx make() {\n    return %s;\n}\n' % alias)

    def test_body_without_member_fields_gets_the_file_scope_declaration(self):
        rule = Construct('regex', 'pattern', (('Rx', '::', 'new'),), 'const Rx {alias} = {callee}({args});',
                         'Build the same Rx once.', decl_top='const Rx {alias} = {callee}({args});')
        src = ('package demo;\n\ninterface Shape {\n    Rx make() {\n'
               '        return Rx::new("a+").unwrap();\n    }\n}\n')
        member = toy(constructs=(rule,), pure=None, header_keywords=frozenset({'package'}))
        self.assertEqual(member.discover(src)[0].variants['pattern_all'],
                         'package demo;\n\ninterface Shape {\nconst Rx _ghost_rx_5_16 = Rx::new("a+");\n\n'
                         '    Rx make() {\n        return _ghost_rx_5_16.unwrap();\n    }\n}\n')
        bare = toy(constructs=(rule,), pure=None, header_keywords=frozenset({'package'}),
                   no_field_types=frozenset({'interface'}))
        sites = bare.discover(src)
        self.assertEqual([(s.name, s.line, s.family, sorted(s.variants)) for s in sites],
                         [('make', 5, 'regex', ['pattern_all'])])
        self.assertEqual(sites[0].variants['pattern_all'],
                         'package demo;\n\nconst Rx _ghost_rx_5_16 = Rx::new("a+");\n\ninterface Shape {\n'
                         '    Rx make() {\n        return _ghost_rx_5_16.unwrap();\n    }\n}\n')

    def test_extra_hook_adds_sites(self):
        def extra(tk, info, cfg):
            out = []
            for fn in info.functions:
                a, b = fn['body']
                for i in range(a, b):
                    if info.owner[i] is fn and tk.sig[i].text == 'mark':
                        line = tk.sig[i].line
                        out.append(Site(fn['name'], line, 'mark', 'reason', {'mark_%d' % line: tk.src}))
                        break
            return out

        pack = make(toy().CONFIG, extra=extra)
        src = 'int f(int n) {\n    mark(n);\n    return n;\n}\n'
        self.assertEqual(found(pack, src), [('f', 2, 'mark', ['mark_2'])])
        self.assertEqual(found(toy(), src), [])

    def test_sigil_parameters_after_a_type(self):
        spec = Spec(line_comments=('//',), char_literals=True, name_start='_$', name_part='_$',
                    operators=C_OPERATORS)
        pack = toy(param_style='type_sigil', sigil='$', spec=spec)
        src = ('int total(int $n, int $xs, int $other = 0) {\n'
               '    int s = 0;\n'
               '    for (int i = 0; i < $n; i++) {\n'
               '        s += abs($n) + $xs.len();\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(pack, src), [('total', 3, 'invariant', ['invariant_3'])])

    def test_generic_types_in_parameters_and_declarations(self):
        pack = toy(param_style='name_colon', decl_keywords=('let',))
        src = ('int total(let n: Box<int>, let xs: Map<string, List<int>>) {\n'
               '    let m: Map<string, int> = 1;\n'
               '    int s = 0;\n'
               '    for (int i = 0; i < n; i++) {\n'
               '        s += abs(m);\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(pack, src), [('total', 4, 'invariant', ['invariant_4'])])

    def test_declaration_keyword_followed_by_a_type(self):
        pack = toy(decl_keywords=('val',))
        src = ('int total(int n) {\n'
               '    val int m = 2;\n'
               '    int s = 0;\n'
               '    for (int i = 0; i < n; i++) {\n'
               '        s += abs(m);\n'
               '    }\n'
               '    return s;\n'
               '}\n')
        self.assertEqual(found(pack, src), [('total', 4, 'invariant', ['invariant_4'])])


if __name__ == '__main__':
    unittest.main(verbosity=2)
