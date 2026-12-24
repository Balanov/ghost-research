"""Kotlin: compile once, hoist a pure loop invariant."""
from ..c_like import Construct, Lang, Pure, make, triple_quoted
from ..core import LexError, Spec

KEYWORDS = frozenset('''as break class continue do else false for fun if in interface is null object
package return super this throw true try typealias typeof val var when while'''.split())

KOTLIN_OPERATORS = ('===', '!==', '..<', '?.', '?:', '::', '->', '..', '==', '!=', '<=', '>=', '&&',
                    '||', '++', '--', '+=', '-=', '*=', '/=', '%=')

def backtick(src, i):
    """A backtick-quoted name is one name token, so spaces and punctuation inside never break lexing."""
    if src[i] != '`':
        return None
    end = src.find('`', i + 1)
    if end < 0:
        raise LexError('unterminated quoted name at line %d' % (src.count('\n', 0, i) + 1))
    return end + 1, 'name'


def template_with_string(src, i):
    """True for a normal string whose ${...} template contains a string literal of its own.

    The shared lexer ends a quoted string at the next unescaped quote, so such a
    template cannot be read as one token; the file is skipped instead of mis-lexed.
    """
    if src[i] != '"' or src.startswith('"""', i):
        return False
    j, n = i + 1, len(src)
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
        elif c == '"':
            return False
        elif c == '\n':
            return False
        elif c == '$' and j + 1 < n and src[j + 1] == '{':
            depth, k = 1, j + 2
            while k < n and depth:
                if src[k] == '"':
                    return True
                if src[k] == '{':
                    depth += 1
                elif src[k] == '}':
                    depth -= 1
                k += 1
            if depth:
                return False
            j = k
        else:
            j += 1
    return False


def raw_string(src, i):
    """Kotlin raw string: a run of three or more quotes closes it and the whole run belongs to the token."""
    if not src.startswith('"""', i):
        return None
    end = src.find('"""', i + 3)
    if end < 0:
        raise LexError('unterminated raw string at line %d' % (src.count('\n', 0, i) + 1))
    end += 3
    while end < len(src) and src[end] == '"':
        end += 1
    return end, 'string'


SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', True),), char_literals=True,
            name_start='_', name_part='_', operators=KOTLIN_OPERATORS,
            specials=(raw_string, triple_quoted('"'), backtick),
            unsupported=(template_with_string,))

_MEMBER = 'private val {alias} = Regex({args})'
_TOP = 'private val {alias} = Regex({args})'
_LOCAL = 'val {alias} = Regex({args})'
_REGEX_REASON = ('Build the same Regex once. Regex is immutable and thread-safe, so a shared val returns '
                 'the same results without rebuilding the pattern on every call; check start-up cost and '
                 'class-initialisation order, since an invalid pattern now fails when the declaration is '
                 'initialised rather than at the first call.')
_INVARIANT_REASON = ('Move the same pure no-argument call before the loop. Nothing in this file reassigns '
                     'the receiver and these Kotlin stdlib methods only read it; check null receivers, locale '
                     'and exceptions, which now happen before the loop even when it runs zero times.')

CONSTRUCTS = (
    Construct('regex', 'regex', (('Regex',),), _MEMBER, _REGEX_REASON, decl_top=_TOP, local_decl=_LOCAL,
              arg_counts=(1,)),
)

CONFIG = Lang(
    code='kotlin', name='Kotlin', extensions=('.kt',), spec=SPEC, keywords=KEYWORDS,
    control=frozenset({'if', 'for', 'while', 'when', 'catch'}),
    function_keywords=('fun',),
    header_keywords=frozenset({'package', 'import'}),
    decl_keywords=('val', 'var'),
    param_style='name_colon',
    for_in=True, loop_parens=True, asi=True,
    mutation_via_call=True, member_write_unstable=True,
    modifiers=frozenset({'public', 'private', 'protected', 'internal', 'open', 'final', 'abstract',
                         'sealed', 'data', 'inner', 'enum', 'annotation', 'companion', 'inline',
                         'noinline', 'crossinline', 'suspend', 'tailrec', 'operator', 'infix',
                         'external', 'lateinit', 'const', 'vararg', 'override', 'expect', 'actual',
                         'value', 'reified'}),
    type_keywords=frozenset({'class', 'interface', 'object', 'enum'}),
    no_field_types=frozenset({'interface'}),
    constructs=CONSTRUCTS,
    pure=Pure(methods=frozenset({'lowercase', 'uppercase', 'trim', 'trimStart', 'trimEnd', 'toString',
                                 'isEmpty', 'isNotEmpty', 'count'})),
    inv_decl='val {alias} = {expr};',
    reason_invariant=_INVARIANT_REASON,
)


_PACK = make(CONFIG)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
