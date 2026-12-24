"""Dart: build one RegExp per declaration, hoist a pure loop invariant.

A RegExp built from one literal pattern is immutable (there is no lastIndex on
Dart's RegExp), so it can move to a static or top-level final. Strings that
interpolate a variable are lexed with their own kind ('interp') and raw
strings (r'...', r"...") and triple-quoted strings are read whole, so no
string is ever mistaken for a literal pattern when it is not one.
"""
from __future__ import annotations

import re
from dataclasses import replace

from ..c_like import Construct, Lang, Pure, make
from ..core import LexError, Spec

KEYWORDS = frozenset('''assert break case catch class const continue default do else enum extends false
final finally for Function if in is new null rethrow return super switch this throw true try var
void while with'''.split())

OPERATORS = ('>>>=', '~/=', '<<=', '>>=', '??=', '...?', '...', '===', '!==', '>>>', '<<', '>>',
             '~/', '??', '?.', '?..', '..', '=>', '==', '!=', '<=', '>=', '&&', '||', '++', '--',
             '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=')


def _ident_char(c):
    return c.isalnum() or c in '_$' or ord(c) > 127


def _skip_block_comment(src, k):
    """Dart block comments nest."""
    depth = 0
    n = len(src)
    while k < n:
        if src.startswith('/*', k):
            depth += 1
            k += 2
        elif src.startswith('*/', k):
            depth -= 1
            k += 2
            if depth == 0:
                return k
        else:
            k += 1
    raise LexError('unterminated comment')


def _skip_interp(src, k):
    """k is just past '${'; return the offset just past the matching '}'."""
    n = len(src)
    depth = 1
    while k < n:
        c = src[k]
        if c in '"\'':
            k = _read_string(src, k)[0]
            continue
        if c == 'r' and k + 1 < n and src[k + 1] in '"\'' and (k == 0 or not _ident_char(src[k - 1])):
            k = _read_string(src, k)[0]
            continue
        if src.startswith('//', k):
            end = src.find('\n', k)
            k = n if end < 0 else end
            continue
        if src.startswith('/*', k):
            k = _skip_block_comment(src, k)
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    raise LexError('unterminated string interpolation')


def _read_string(src, i):
    """A Dart string literal at i: optional r prefix, single or double quotes, triple quoted."""
    n = len(src)
    raw = False
    j = i
    if src[j] == 'r' and j + 1 < n and src[j + 1] in '"\'':
        raw = True
        j += 1
    q = src[j]
    triple = src.startswith(q * 3, j)
    delim = q * 3 if triple else q
    k = j + len(delim)
    if raw:
        end = src.find(delim, k)
        if end < 0:
            raise LexError('unterminated raw string')
        return end + len(delim), 'string'
    interp = False
    while k < n:
        c = src[k]
        if c == '\\':
            k += 2
            continue
        if src.startswith(delim, k):
            return k + len(delim), ('interp' if interp else 'string')
        if not triple and c == '\n':
            raise LexError('unterminated string')
        if c == '$' and k + 1 < n:
            nxt = src[k + 1]
            if nxt == '{':
                interp = True
                k = _skip_interp(src, k + 2)
                continue
            if nxt == '_' or nxt.isalpha() or ord(nxt) > 127:
                interp = True
                k += 2
                while k < n and _ident_char(src[k]):
                    k += 1
                continue
        k += 1
    raise LexError('unterminated string')


def dart_string(src, i):
    """Specials hook: every Dart string form at i, or None."""
    c = src[i]
    if c in '"\'' or (c == 'r' and i + 1 < len(src) and src[i + 1] in '"\''):
        return _read_string(src, i)
    return None


SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', True),), char_literals=True,
            name_start='_$', name_part='_$', operators=OPERATORS, shebang=True,
            specials=(dart_string,))

_MEMBER = 'static final RegExp {alias} = RegExp({args});'
_LOCAL = 'final RegExp {alias} = RegExp({args});'
_REASON = ('Build the same RegExp once. RegExp is immutable and has no lastIndex, so one shared '
           'instance is safe; check start-up cost and that an invalid pattern now fails when the '
           'declaration initialises instead of on every call.')
_REASON_INVARIANT = ('Candidate invariant: the same pure call on a name the file does not change '
                     'runs before the loop instead of on every iteration. Check null values, parse '
                     'exceptions that now happen even when the loop does not run, mutation and side '
                     'effects before hoisting.')

CONSTRUCTS = (
    Construct('regex', 'pattern', (('RegExp',),), _MEMBER, _REASON,
              decl_top=_LOCAL, local_decl=_LOCAL, arg_counts=(1,)),
)

_FUNCTIONS = (('int', 'parse', 1, 1), ('double', 'parse', 1, 1), ('num', 'parse', 1, 1),
              ('DateTime', 'parse', 1, 1), ('Uri', 'parse', 1, 1))

CONFIG = Lang(
    code='dart', name='Dart', extensions=('.dart',), spec=SPEC, keywords=KEYWORDS,
    typed_functions=True, typed_decls=True,
    decl_keywords=('var',),
    modifiers=frozenset({'abstract', 'base', 'const', 'covariant', 'external', 'factory', 'final',
                         'late', 'required', 'sealed', 'static'}),
    type_words=frozenset({'void', 'int', 'double', 'num', 'bool', 'dynamic', 'Function', 'Null',
                          'Never'}),
    type_keywords=frozenset({'class', 'mixin', 'extension', 'enum', 'typedef'}),
    no_field_types=frozenset({'mixin', 'extension', 'enum', 'typedef'}),
    param_style='type_first',
    for_in=True, loop_parens=True,
    mutation_via_call=True, member_write_unstable=True,
    constructs=CONSTRUCTS,
    pure=Pure(methods=frozenset({'toLowerCase', 'toUpperCase', 'trim', 'toString'}),
              functions=_FUNCTIONS),
    inv_decl='final {alias} = {expr};',
    reason_invariant=_REASON_INVARIANT,
)

_SHADOW = re.compile(r'\b(?:class|mixin|extension(?:\s+type)?|enum|typedef)\s+RegExp\b')
_NEW_RX = re.compile(r'\bnew\s+RegExp\s*\(')


def prepare(src):
    """No RegExp family in a file that redefines RegExp or builds it with new."""
    if _SHADOW.search(src) or _NEW_RX.search(src):
        return replace(CONFIG, constructs=())
    return CONFIG


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
