"""Java: compile once, hoist a pure loop invariant."""
import re
from dataclasses import replace

from ..c_like import C_OPERATORS, Construct, Lang, Pure, make, triple_quoted
from ..core import Spec

KEYWORDS = frozenset('''abstract assert boolean break byte case catch char class const continue default do
double else enum extends final finally float for goto if implements import instanceof int interface long
native new package private protected public return short static strictfp super switch synchronized this
throw throws transient try void volatile while _'''.split())

SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', False),), char_literals=True,
            name_start='_$', name_part='_$', operators=C_OPERATORS, specials=(triple_quoted('"'),))

# The qualified name keeps a patch compilable in a file that never imports java.util.regex.Pattern,
# which is the usual case for a file that only calls String.matches, replaceAll or split.
_FIELD = 'private static final java.util.regex.Pattern {alias} = {callee}({args});'
_FIELD0 = 'private static final java.util.regex.Pattern {alias} = java.util.regex.Pattern.compile({arg0});'
_COMPILE = ('Compile the same regular expression once. Pattern is immutable and thread-safe, so a static '
            'field avoids compiling on every call; check class-init order and startup cost.')
_MATCHES = ('String.matches compiles the pattern on every call. A static Pattern gives the same answer '
            'without recompiling; check null handling.')
_REPLACE = ('String.replaceAll compiles the pattern on every call. A static Pattern gives the same '
            'string without recompiling; check null handling.')
_SPLIT = ('String.split compiles the pattern on every call unless the pattern is one plain character. '
          'A static Pattern returns the same array; check null handling.')

CONSTRUCTS = (
    Construct('regex', 'pattern', (('Pattern', '.', 'compile'),), _FIELD, _COMPILE, arg_counts=(1, 2)),
    Construct('regex', 'pattern', ((None, '.', 'matches'),), _FIELD0, _MATCHES, arg_counts=(1,),
              all_literal=True, receiver_type='String', usage='{alias}.matcher({recv}).matches()'),
    Construct('regex', 'pattern', ((None, '.', 'replaceAll'),), _FIELD0, _REPLACE, arg_counts=(2,),
              receiver_type='String', usage='{alias}.matcher({recv}).replaceAll({arg1})'),
    Construct('regex', 'pattern', ((None, '.', 'split'),), _FIELD0, _SPLIT, arg_counts=(1,),
              all_literal=True, receiver_type='String', usage='{alias}.split({recv})',
              skip_plain_single=True),
    Construct('regex', 'pattern', ((None, '.', 'split'),), _FIELD0, _SPLIT, arg_counts=(2,),
              receiver_type='String', usage='{alias}.split({recv}, {arg1})',
              skip_plain_single=True),
)

CONFIG = Lang(
    code='java', name='Java', extensions=('.java',), spec=SPEC, keywords=KEYWORDS,
    method_style=True, generics_after_name=True,
    decl_keywords=('var',), typed_decls=True,
    modifiers=frozenset({'public', 'private', 'protected', 'static', 'final', 'abstract', 'synchronized',
                         'native', 'transient', 'volatile', 'strictfp', 'sealed', 'default'}),
    type_words=frozenset({'boolean', 'byte', 'char', 'double', 'float', 'int', 'long', 'short', 'void'}),
    type_keywords=frozenset({'class', 'interface', 'enum', 'record'}),
    no_field_types=frozenset({'interface'}),
    constructs=CONSTRUCTS,
    # Every hoisted call gets an explicit type, so a patch compiles on Java 8 as well.
    # The Math overloads are left out: their return type depends on the argument type.
    pure=Pure(methods=frozenset({'toLowerCase', 'toUpperCase', 'trim'}),
              functions=(('Integer', 'parseInt', 1, 1, 'final int {alias} = {expr};'),
                         ('Long', 'parseLong', 1, 1, 'final long {alias} = {expr};'),
                         ('Double', 'parseDouble', 1, 1, 'final double {alias} = {expr};'),
                         ('Boolean', 'parseBoolean', 1, 1, 'final boolean {alias} = {expr};'))),
    inv_decl='final String {alias} = {expr};',
)

_OWN_PATTERN = re.compile(r'\b(?:class|interface|enum|record)\s+Pattern\b')


def prepare(src):
    """A file that declares its own Pattern type is left alone."""
    return replace(CONFIG, constructs=()) if _OWN_PATTERN.search(src) else CONFIG


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.discover)
