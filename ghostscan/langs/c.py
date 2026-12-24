"""C: hoist a pure numeric loop invariant. Syntactic hypotheses only.

Only by-value numeric functions from <math.h>, <ctype.h> and <stdlib.h> are
considered. Functions that take pointer arguments (strlen, strcmp, atoi,
strtol and the like) are deliberately excluded: aliasing cannot be checked
syntactically, so a hoisted call through a pointer could observe or change
memory that the loop modifies.
"""
from dataclasses import replace
import re

from ..c_like import C_OPERATORS, Lang, Pure, make, prefixed
from ..core import LexError, Spec

KEYWORDS = frozenset('''auto break case char const continue default do double else enum extern float for
goto if inline int long register restrict return short signed sizeof static struct switch typedef union
unsigned void volatile while _Alignas _Alignof _Atomic _Bool _Complex _Generic _Imaginary _Noreturn
_Static_assert _Thread_local'''.split())

TYPE_WORDS = frozenset('''char double float int long short signed unsigned void _Bool _Complex
_Atomic struct union enum const static extern register volatile auto inline restrict _Alignas
_Noreturn _Thread_local typedef'''.split())

MODIFIERS = frozenset('''auto const extern inline register restrict static volatile signed unsigned
_Atomic _Noreturn _Thread_local'''.split())


def preprocessor(src, i):
    """A preprocessor line, with backslash-newline continuations and comments, as one comment token."""
    if src[i] != '#':
        return None
    start = src.rfind('\n', 0, i) + 1
    if src[start:i].strip():
        return None
    n = len(src)
    j = i
    while j < n:
        c = src[j]
        if c == '\\' and src[j + 1:j + 2] == '\n':
            j += 2
            continue
        if c == '\\' and src[j + 1:j + 3] == '\r\n':
            j += 3
            continue
        if c == '\n':
            return j, 'comment'
        if src.startswith('/*', j):
            end = src.find('*/', j + 2)
            if end < 0:
                raise LexError('unterminated comment')
            j = end + 2
            continue
        j += 1
    return n, 'comment'


SPEC = Spec(
    line_comments=('//',),
    block_comments=(('/*', '*/', False),),
    char_literals=True,
    operators=C_OPERATORS,
    specials=(preprocessor, prefixed(('u8', 'u', 'U', 'L'))),
)

INT_DECL = 'const int {alias} = {expr};'
LONG_DECL = 'const long {alias} = {expr};'
LLONG_DECL = 'const long long {alias} = {expr};'
DOUBLE_DECL = 'const double {alias} = {expr};'
FLOAT_DECL = 'const float {alias} = {expr};'

FUNCTIONS = (
    (None, 'abs', 1, 1, INT_DECL),
    (None, 'labs', 1, 1, LONG_DECL),
    (None, 'llabs', 1, 1, LLONG_DECL),
    (None, 'fabs', 1, 1, DOUBLE_DECL),
    (None, 'sqrt', 1, 1, DOUBLE_DECL),
    (None, 'floor', 1, 1, DOUBLE_DECL),
    (None, 'ceil', 1, 1, DOUBLE_DECL),
    (None, 'round', 1, 1, DOUBLE_DECL),
    (None, 'pow', 2, 2, DOUBLE_DECL),
    (None, 'fmin', 2, 2, DOUBLE_DECL),
    (None, 'fmax', 2, 2, DOUBLE_DECL),
    (None, 'fabsf', 1, 1, FLOAT_DECL),
    (None, 'sqrtf', 1, 1, FLOAT_DECL),
    (None, 'toupper', 1, 1, INT_DECL),
    (None, 'tolower', 1, 1, INT_DECL),
    (None, 'isdigit', 1, 1, INT_DECL),
    (None, 'isalpha', 1, 1, INT_DECL),
    (None, 'isalnum', 1, 1, INT_DECL),
    (None, 'isspace', 1, 1, INT_DECL),
    (None, 'isupper', 1, 1, INT_DECL),
    (None, 'islower', 1, 1, INT_DECL),
    (None, 'isxdigit', 1, 1, INT_DECL),
    (None, 'ispunct', 1, 1, INT_DECL),
)

REASON_INVARIANT = (
    'Candidate invariant: the call depends only on its by-value arguments, so it can be computed '
    'once before the loop. Check aliasing (functions that take pointers, such as strlen, are never '
    'considered), the current locale for <ctype.h> functions, macro redefinition of the name, errno '
    'or floating-point environment changes, and whether the loop may run zero times.'
)

CONFIG = Lang(
    code='c', name='C', extensions=('.c',), spec=SPEC, keywords=KEYWORDS,
    typed_functions=True, typed_decls=True, param_style='type_first',
    mutation_via_call=True, member_write_unstable=True, address_of=True,
    modifiers=MODIFIERS, type_words=TYPE_WORDS,
    type_keywords=frozenset({'struct', 'union', 'enum'}),
    pure=Pure(functions=FUNCTIONS),
    inv_decl=INT_DECL,
    reason_invariant=REASON_INVARIANT,
)

_DEFINE = re.compile(r'^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)', re.MULTILINE)


def prepare(src):
    """Drop a pure function whose name this file defines as a macro."""
    defined = set(_DEFINE.findall(src))
    if not defined:
        return CONFIG
    kept = tuple(f for f in CONFIG.pure.functions if f[1] not in defined)
    if len(kept) == len(CONFIG.pure.functions):
        return CONFIG
    return replace(CONFIG, pure=replace(CONFIG.pure, functions=kept))


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
