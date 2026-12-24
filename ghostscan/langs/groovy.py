"""Groovy: compile a literal Pattern once, hoist a pure loop invariant.

Covered:
- `Pattern.compile("literal")` inside a method of a class, trait or enum (with
  `def`, with a return type, or with modifiers) becomes a private static final
  Pattern field; inside a method of an anonymous class that is itself inside a
  method it becomes a final Pattern field next to that method. The argument
  must be one string literal: single-quoted, double-quoted without ``$name``
  or ``${...}`` interpolation, or triple-quoted. Files where java.util.regex
  does not bind Pattern through a plain import, that declare their own Pattern,
  or that declare an interface (a Groovy interface rejects a private field) are
  left alone.
- a no-argument pure call on a stable name inside a loop: toLowerCase,
  toUpperCase, trim, size, length, isEmpty, toString, and the static calls
  Math.abs, Math.sqrt, Math.floor, Math.ceil, Math.round, Math.max, Math.min,
  Integer.parseInt, Long.parseLong and Double.parseDouble.

Not covered: methods at script file scope (Groovy rejects `private static
final` there, and a plain `final` at that level is only a local of `run()`
that script methods cannot see), constructors, slashy strings `/.../` and
dollar-slashy strings `$/.../$ ` (a `/` where a value is expected is reported
as an unsupported literal, so the whole file is skipped instead of mis-lexed),
and files with a braceless or single-statement loop header, which are skipped
by the invariant rule because the engine cannot tell which brace is the body.
"""
from __future__ import annotations

import re
from dataclasses import replace

from ..c_like import C_OPERATORS, Construct, Lang, Pure, make
from ..core import LexError, Lexer, Spec, StructureError, Tokens

KEYWORDS = frozenset('''abstract as assert boolean break byte case catch char class const
continue def default do double else enum extends false final finally float for goto if implements
import in instanceof int interface long native new null package private protected public return
short static strictfp super switch synchronized this threadSafe throw throws transient true try
void volatile while'''.split())

GROOVY_OPERATORS = C_OPERATORS + ('==~', '<=>', '=~', '**=', '?=', '?:', '*.', '..<', '..', '**')

GROOVY_ASSIGN = frozenset({'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=', '>>>=',
                           '**=', '?=', '<<'})

_VALUES_BEFORE = frozenset('=(,[{;:!?&|~^+-*%<>@')
_WORDS_BEFORE = frozenset({'return', 'assert', 'case', 'in', 'yield', 'else', 'do', 'throw', 'as',
                           'instanceof', 'new', 'default'})


def _ident_char(c):
    return c.isalnum() or c in '_$' or ord(c) > 127


def _skip_block_comment(src, k):
    end = src.find('*/', k + 2)
    if end < 0:
        raise LexError('unterminated comment')
    return end + 2


def _skip_interp(src, k):
    """k is just past '${'; return the offset just past the matching '}'."""
    n = len(src)
    depth = 1
    while k < n:
        c = src[k]
        if src.startswith('//', k):
            end = src.find('\n', k)
            k = n if end < 0 else end
            continue
        if src.startswith('/*', k):
            k = _skip_block_comment(src, k)
            continue
        if c in '"\'':
            k = _read_string(src, k)[0]
            continue
        if c == '/' and not src.startswith(('//', '/*', '/='), k) and _slashy_start(src, k):
            raise LexError('unsupported slashy string inside a GString')
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    raise LexError('unterminated string interpolation')


def _read_string(src, i):
    """A Groovy string at i: single, double, triple single or triple double quoted. Returns (end, kind).

    A double-quoted string with $name or ${...} is a GString: it is read whole
    (interpolations may contain braces, quotes and comments) and its kind is
    'interp', so it is never mistaken for a literal pattern. Escapes and the
    closing delimiter are the same in a GString as in a plain string.
    """
    q = src[i]
    triple = src.startswith(q * 3, i)
    delim = q * 3 if triple else q
    k = i + len(delim)
    n = len(src)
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
        if q == '"' and c == '$' and k + 1 < n:
            nxt = src[k + 1]
            if nxt == '{':
                interp = True
                k = _skip_interp(src, k + 2)
                continue
            if nxt == '_' or nxt.isalpha():
                interp = True
                k += 2
                while k < n and _ident_char(src[k]):
                    k += 1
                continue
        k += 1
    raise LexError('unterminated string')


def groovy_string(src, i):
    """Specials hook: every Groovy quoted string form at i, or None."""
    if src[i] in '"\'':
        return _read_string(src, i)
    return None


def _slashy_start(src, i):
    """True when the '/' at i stands where a value begins, so it opens a slashy string.

    Division follows a value, so a '/' directly after a name, number, closing
    bracket or quoted string is left alone. The check is deliberately
    conservative: a false positive skips one file, never patches it.
    """
    if src[i] != '/' or src.startswith(('//', '/*', '/='), i):
        return False
    j = i - 1
    while j >= 0 and src[j] in ' \t\r\n\f':
        j -= 1
    if j < 0:
        return True
    p = src[j]
    if p in _VALUES_BEFORE:
        return True
    if p.isalnum() or p in '_$':
        e = j
        while e >= 0 and (src[e].isalnum() or src[e] in '_$'):
            e -= 1
        return src[e + 1:j + 1] in _WORDS_BEFORE
    return False


def _unsupported_literal(src, i):
    c = src[i]
    if c == '/' and _slashy_start(src, i):
        return True
    return src.startswith('$/', i)


SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', False),), name_start='_$',
            name_part='_$', operators=GROOVY_OPERATORS, specials=(groovy_string,),
            unsupported=(_unsupported_literal,))

_MEMBER = 'private static final Pattern {alias} = Pattern.compile({args});'
_LOCAL = 'final Pattern {alias} = Pattern.compile({args});'
_REGEX_REASON = ('Build the same Pattern once. Pattern is immutable and thread-safe, so a shared '
                 'field avoids compiling the pattern on every call; check start-up cost and '
                 'class-initialisation order, since an invalid pattern now fails when the field is '
                 'initialised rather than at the first call.')
_INVARIANT_REASON = ('Move the same pure no-argument call before the loop. Nothing in this file '
                     'reassigns the receiver or its arguments and these library methods only read '
                     'them; check null receivers, locale, and exceptions, which now happen before '
                     'the loop even when it runs zero times.')

CONSTRUCTS = (
    Construct('regex', 'rx', (('Pattern', '.', 'compile'),), _MEMBER, _REGEX_REASON,
              local_decl=_LOCAL, arg_counts=(1,)),
)

CONFIG = Lang(
    code='groovy', name='Groovy', extensions=('.groovy',), spec=SPEC, keywords=KEYWORDS,
    control=frozenset({'if', 'for', 'while', 'switch', 'catch', 'synchronized', 'try', 'else', 'do'}),
    function_keywords=('def',),
    typed_functions=True, typed_need_type=True, brace_same_line=True,
    param_style='type_first',
    decl_keywords=('def',), typed_decls=True,
    type_words=frozenset({'boolean', 'byte', 'char', 'short', 'int', 'long', 'float', 'double',
                          'void'}),
    type_keywords=frozenset({'class', 'interface', 'trait', 'enum'}),
    for_in=True, loop_parens=True, asi=True,
    assign_ops=GROOVY_ASSIGN,
    mutation_via_call=True, member_write_unstable=True,
    constructs=CONSTRUCTS,
    pure=Pure(methods=frozenset({'toLowerCase', 'toUpperCase', 'trim', 'size', 'length', 'isEmpty',
                                 'toString'}),
              functions=(('Math', 'abs', 1, 1), ('Math', 'sqrt', 1, 1), ('Math', 'floor', 1, 1),
                         ('Math', 'ceil', 1, 1), ('Math', 'round', 1, 1), ('Math', 'max', 2, 2),
                         ('Math', 'min', 2, 2), ('Integer', 'parseInt', 1, 1),
                         ('Long', 'parseLong', 1, 1), ('Double', 'parseDouble', 1, 1))),
    inv_decl='def {alias} = {expr}',
    reason_invariant=_INVARIANT_REASON,
)

_LOOP_LINE = re.compile(r'^\s*(?:for|while)\b(.*)$')


def _hazardous_loop(src):
    lines = src.splitlines()
    for k, line in enumerate(lines):
        m = _LOOP_LINE.match(line)
        if not m:
            continue
        if '{' in m.group(1):
            continue
        nxt = next((l.strip() for l in lines[k + 1:] if l.strip()), '')
        if nxt.startswith('{'):
            continue
        return True
    return False


def _significant(src):
    try:
        return Tokens(src, Lexer(SPEC).lex(src)).sig
    except (LexError, StructureError):
        return None


def _pattern_state(toks):
    """(bound, shadowed): a plain import binds Pattern to java.util.regex, and nothing else does."""
    bound = False
    shadow = False
    n = len(toks)
    k = 0
    while k < n:
        t = toks[k]
        if t.kind == 'name' and t.text == 'import':
            seg = []
            j = k + 1
            while j < n and toks[j].line == t.line and not (
                    toks[j].kind == 'punct' and toks[j].text == ';'):
                seg.append(toks[j].text)
                j += 1
            if seg and seg[0] != 'static':
                alias = None
                if 'as' in seg:
                    p = seg.index('as')
                    alias = seg[p + 1] if p + 1 < len(seg) else None
                    seg = seg[:p]
                path = ''.join(seg)
                if path == 'java.util.regex.*':
                    if alias is None:
                        bound = True
                elif path == 'java.util.regex.Pattern':
                    if alias is None or alias == 'Pattern':
                        bound = True
                elif alias == 'Pattern' or (alias is None and path.rsplit('.', 1)[-1] == 'Pattern'):
                    shadow = True
            k = j
            continue
        k += 1
    return bound, shadow


def _declares(toks, names, word=None):
    for k, t in enumerate(toks):
        if word is not None:
            if t.kind == 'name' and t.text in names and k + 1 < len(toks) \
                    and toks[k + 1].kind == 'name' and toks[k + 1].text == word:
                return True
        elif t.kind == 'name' and t.text in names:
            return True
    return False


def prepare(src):
    cfg = CONFIG
    toks = _significant(src)
    if toks is not None:
        bound, shadow = _pattern_state(toks)
        if not bound or shadow or _declares(toks, ('interface', 'trait'), 'Pattern') \
                or _declares(toks, ('class', 'enum', 'def'), 'Pattern') \
                or any(t.kind == 'name' and t.text == 'interface' and k + 1 < len(toks)
                       and toks[k + 1].kind == 'name' for k, t in enumerate(toks)):
            cfg = replace(cfg, constructs=())
    if _hazardous_loop(src):
        cfg = replace(cfg, pure=None)
    return cfg


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
