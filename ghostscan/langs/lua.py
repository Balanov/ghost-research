"""Lua: hoist a pure library call out of a loop.

Lua patterns cannot be precompiled, so this pack has only the invariant
family: there is no construct family because there is no stateless object the
library builds from a pattern literal.
"""
import re

from ..core import LexError, Spec
from ..end_like import Block, Lang, Pure, make

KEYWORDS = frozenset('''and break do else elseif end false for function goto if in local nil not or
repeat return then true until while'''.split())

_LONG_OPEN = re.compile(r'\[(=*)\[')
_HEX = re.compile(r'0[xX](?:[0-9a-fA-F]+(?:\.[0-9a-fA-F]*)?|\.[0-9a-fA-F]+)(?:[pP][+-]?[0-9]+)?')
_DEC = re.compile(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def _long_open(src, i):
    """(end of opener, level) when src[i:] starts a long bracket [=*[."""
    m = _LONG_OPEN.match(src, i)
    if m is None:
        return None
    return m.end(), len(m.group(1))


def lua_comment(src, i):
    """-- line comment, --[[ ]] and --[==[ ]==] long comments."""
    if not src.startswith('--', i):
        return None
    got = _long_open(src, i + 2)
    if got is not None:
        start, level = got
        close = ']' + '=' * level + ']'
        end = src.find(close, start)
        if end < 0:
            raise LexError('unterminated long comment at line %d' % (src.count('\n', 0, i) + 1))
        return end + len(close), 'comment'
    end = src.find('\n', i)
    if end < 0:
        end = len(src)
    return end, 'comment'


def lua_long_string(src, i):
    """[[ ]] and [==[ ]==] long strings."""
    if src[i] != '[':
        return None
    got = _long_open(src, i)
    if got is None:
        return None
    start, level = got
    close = ']' + '=' * level + ']'
    end = src.find(close, start)
    if end < 0:
        raise LexError('unterminated long string at line %d' % (src.count('\n', 0, i) + 1))
    return end + len(close), 'string'


def lua_number(src, i):
    """Decimal and hexadecimal numerals, including hex floats (0x1.8p3)."""
    c = src[i]
    if not (c.isdigit() or (c == '.' and i + 1 < len(src) and src[i + 1].isdigit())):
        return None
    pattern = _HEX if (c == '0' and i + 1 < len(src) and src[i + 1] in 'xX') else _DEC
    m = pattern.match(src, i)
    if m is None:
        return None
    return m.end(), 'number'


SPEC = Spec(line_comments=(), block_comments=(), char_literals=False, shebang=True,
            operators=('...', '..', '==', '~=', '<=', '>=', '//', '<<', '>>', '::'),
            specials=(lua_comment, lua_long_string, lua_number))

BLOCKS = (
    Block('function', kind='function'),
    Block('if', kind='block', header=('then',), reopen=('elseif',),
          continuations=('elseif', 'else')),
    Block('while', kind='loop', header=('do',)),
    Block('for', kind='loop', header=('do',)),
    Block('do', kind='block'),
    Block('repeat', kind='loop', closer='until'),
)

PURE_FUNCTIONS = (
    ('string', 'lower', 1, 1),
    ('string', 'upper', 1, 1),
    ('string', 'len', 1, 1),
    ('string', 'reverse', 1, 1),
    ('math', 'floor', 1, 1),
    ('math', 'ceil', 1, 1),
    ('math', 'abs', 1, 1),
    ('math', 'sqrt', 1, 1),
    ('math', 'max', 1, None),
    ('math', 'min', 1, None),
    (None, 'tostring', 1, 1),
    (None, 'tonumber', 1, 2),
)

CONFIG = Lang(
    code='lua', name='Lua', extensions=('.lua',), spec=SPEC, keywords=KEYWORDS,
    blocks=BLOCKS,
    function_keywords=('function',), function_prefixes=('local',),
    function_name_ops=('.', ':'), function_bindings=('=',),
    for_keywords=('for',), for_in_words=('in',),
    decl_keywords=('local',), decl_attributes=True,
    param_style='plain',
    asi=True, statement_boundary_words=frozenset({'end', 'then', 'do', 'else', 'repeat'}),
    literal_keywords=frozenset({'true', 'false', 'nil'}),
    label_style='double_colon',
    assign_ops=frozenset({'='}), incdec=frozenset(),
    multi_assign=True, brace_is_table=True, member_write_unstable=True,
    mutation_via_call=True, stable_lexical=True,
    qualifiers=('.', ':'), call_quals=('.',),
    pure=Pure(functions=PURE_FUNCTIONS),
    inv_decl='local {alias} = {expr}',
    reason_invariant=('Hoist the same pure library call out of the loop so it is evaluated once. Check that '
                      'its arguments do not change in the loop and that no error or metamethod side effect '
                      'depends on when it runs.'),
)

_PACK = make(CONFIG)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
