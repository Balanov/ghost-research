"""PHP: build a DateTimeZone once per function, hoist a pure loop invariant.

There is no regex family here: PHP keeps compiled PCRE patterns in a
per-process cache, so a literal pattern passed to preg_* is not recompiled on
every call and hoisting it would not save a compilation.

Lexer limits: heredoc/nowdoc (<<<), variable variables (${...} or $$x) and
the backtick shell operator end the scan of the file as unsupported instead of
being guessed. Double-quoted strings that interpolate a variable are lexed
with their own kind ('interp'), so they never count as literal arguments.
PHP 8 attributes (#[...]) are read as '#' line comments, so code inside an
attribute is ignored rather than mis-read.
"""
from __future__ import annotations

import re
from dataclasses import replace

from .. import c_like
from ..c_like import Construct, Lang, Pure, make
from ..core import LexError, Lexer, Spec, Tokens, is_punct as _is

KEYWORDS = frozenset('''abstract and array as break callable case catch class clone const continue declare
default die do echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile enum eval
exit extends final finally fn for foreach function global goto if implements include include_once
instanceof insteadof interface isset match namespace new or print private protected public readonly
require require_once return static switch throw trait try use var while xor yield true false null self
parent __halt_compiler'''.split())
# 'unset' and 'list' stay identifiers on purpose: unset($x) writes $x and
# list($a, $b) = ... assigns both, so both are counted as calls (risky arguments).

OPERATORS = ('<<=', '>>=', '**=', '??=', '<=>', '===', '!==', '...', '**', '??', '?->', '->', '=>',
             '::', '<<', '>>', '<=', '>=', '==', '!=', '<>', '&&', '||', '++', '--', '+=', '-=', '*=',
             '/=', '.=', '%=', '&=', '|=', '^=')
ASSIGN_OPS = frozenset({'=', '+=', '-=', '*=', '/=', '.=', '%=', '**=', '&=', '|=', '^=', '<<=', '>>=',
                        '??='})


def _double_quoted(src, i):
    """PHP "..." from the opening quote; kind 'interp' when it interpolates a variable."""
    j = i + 1
    n = len(src)
    interp = False
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '"':
            return j + 1, ('interp' if interp else 'string')
        if c == '$' and j + 1 < n:
            nxt = src[j + 1]
            if nxt in '{_' or nxt.isalpha() or ord(nxt) > 127:
                interp = True
        j += 1
    raise LexError('unterminated string')


def _php_string(src, i):
    """Double-quoted and b-prefixed strings; single-quoted strings use the plain lexer."""
    c = src[i]
    if c == '"':
        return _double_quoted(src, i)
    if c in 'bB' and i + 1 < len(src) and src[i + 1] in '"\'':
        if src[i + 1] == '"':
            return _double_quoted(src, i + 1)
        return Lexer._string_end(src, i + 1, "'", 0), 'string'
    return None


def _unsupported(src, i):
    """Heredoc/nowdoc, variable variables and backtick shell execution are not read."""
    return (src.startswith('<<<', i) or src.startswith('${', i) or src.startswith('$$', i)
            or src[i] == '`')


SPEC = Spec(line_comments=('//', '#'), block_comments=(('/*', '*/', False),), char_literals=False,
            name_start='_$\\', name_part='_$\\', operators=OPERATORS, specials=(_php_string,),
            unsupported=(_unsupported,))

_REASON_ZONE = ('Build the same DateTimeZone once instead of on every call. DateTimeZone is immutable, '
                'so one instance per process is safe and is shared between calls; check start-up cost '
                'and exception timing.')
_REASON_INVARIANT = ('Candidate invariant: the same pure call on a name the file does not change runs '
                     'before the loop instead of on every iteration. Check null values, exceptions, '
                     'locale-sensitive string functions, references and side effects before hoisting.')

CONSTRUCTS = (
    Construct('construct', 'object', (('new', 'DateTimeZone'),),
              'static {alias} = new DateTimeZone({args});', _REASON_ZONE,
              scope='function', arg_counts=(1,)),
)

_ONE = ('strlen', 'strtolower', 'strtoupper', 'trim', 'ltrim', 'rtrim', 'intval', 'floatval',
        'abs', 'floor', 'ceil', 'round', 'count')
_FUNCTIONS = tuple((None, n, 1, 1) for n in _ONE) + ((None, 'max', 2, 2), (None, 'min', 2, 2))
_PURE_NAMES = frozenset([f[1] for f in _FUNCTIONS])
_PURE = Pure(methods=frozenset(), functions=_FUNCTIONS)

CONFIG = Lang(
    code='php', name='PHP', extensions=('.php',), spec=SPEC, keywords=KEYWORDS,
    skip_dirs=('vendor',),
    function_keywords=('function',),
    param_style='type_sigil', sigil='$',
    implicit_locals=True, foreach=('foreach',),
    assign_ops=ASSIGN_OPS, address_of=True,
    mutation_via_call=True, member_write_unstable=True,
    alias='$_ghost_{kind}_{line}_{col}',
    constructs=CONSTRUCTS,
    pure=_PURE,
    inv_decl='${alias} = {expr};',
    reason_invariant=_REASON_INVARIANT,
)

_USE = re.compile(r'\buse\s+([^;]+);')
_NAMESPACE = re.compile(r'(?m)^[ \t]*namespace\s+[A-Za-z_\\]')
_OWN_ZONE = re.compile(r'\b(?:class|interface|trait|enum)\s+DateTimeZone\b')


def _use_items(body):
    """Yield (kind, local name, source name) for each entry of a use statement body."""
    kind = ''
    body = body.strip()
    for kw in ('function', 'const'):
        if body.startswith(kw) and len(body) > len(kw) and body[len(kw)].isspace():
            kind, body = kw, body[len(kw):].strip()
            break
    for item in body.replace('{', ',').replace('}', ',').split(','):
        item = item.strip()
        if not item:
            continue
        parts = re.split(r'\s+as\s+', item, maxsplit=1)
        source = parts[0].strip().lstrip('\\')
        local = parts[1].strip() if len(parts) > 1 else source.rsplit('\\', 1)[-1]
        if local:
            yield kind, local, source


def _hazards(src):
    """Scoping limits the frozen engine does not see in PHP.

    Returns (no_invariant, no_construct): a function keyword inside a loop body
    means a pure call could sit in a closure whose scope has no 'use' for a
    hoisted variable, or in a nested function; and a construct in the parameter
    default of a nested function would become a variable in a constant
    expression. Eval and extract may also rebind any local name.
    """
    tk = Tokens(src, Lexer(SPEC).lex(src))
    sig = tk.sig
    info = c_like._Info(tk, CONFIG)
    targets = set()
    for i, t in enumerate(sig):
        if t.kind == 'name' and t.text == 'foreach' and _is(tk, i + 1, '('):
            close = tk.closer(i + 1)
            j = i + 2
            while j < close and not (sig[j].kind == 'name' and sig[j].text == 'as'):
                j += 1
            for k in range(j + 1, close):
                x = sig[k]
                if x.kind == 'name' and x.text.startswith('$') and x.text not in KEYWORDS:
                    targets.add(x.text)
        elif t.kind == 'name' and t.text == 'catch' and _is(tk, i + 1, '('):
            close = tk.closer(i + 1)
            for k in range(i + 2, close):
                x = sig[k]
                if x.kind == 'name' and x.text.startswith('$') and x.text not in KEYWORDS:
                    targets.add(x.text)
        elif t.kind == 'punct' and t.text == ']' and i + 1 < len(sig) and sig[i + 1].kind == 'punct' \
                and sig[i + 1].text in ASSIGN_OPS:
            op = tk.open_of.get(i)
            if op is None or op == 0:
                continue
            prev = sig[op - 1]
            if not (prev.kind == 'punct' and prev.text in (';', '{', '}', ',', '(', '=', '=>')):
                continue
            for k in range(op + 1, i):
                x = sig[k]
                if x.kind == 'name' and x.text.startswith('$') and x.text not in KEYWORDS:
                    targets.add(x.text)
    no_invariant = bool(targets & set(info.decls))
    for lp in info.loops:
        if no_invariant:
            break
        call = c_like._first_call(tk, CONFIG, info, lp)
        if call is None:
            continue
        if info.owner[call[0]] is not info.owner[lp['start']]:
            no_invariant = True
            break
        a, b = lp['body']
        for i in range(a, b):
            t = sig[i]
            if t.kind == 'name' and t.text in ('eval', 'extract') and _is(tk, i + 1, '(') \
                    and not (i >= 1 and sig[i - 1].kind == 'punct' and sig[i - 1].text in ('->', '::', '?->')):
                no_invariant = True
                break
    params = [(f['params'][0] - 1, f['params'][1]) for f in info.functions]
    for i, t in enumerate(sig[:-1]):
        if t.kind == 'name' and t.text == 'fn' and _is(tk, i + 1, '('):
            params.append((i + 1, tk.closer(i + 1)))
    no_construct = False
    for i, t in enumerate(sig[:-2]):
        if not (t.kind == 'name' and t.text == 'new' and sig[i + 1].kind == 'name'
                and sig[i + 1].text == 'DateTimeZone' and _is(tk, i + 2, '(')):
            continue
        if info.owner[i] is None:
            continue
        if any(s < i < e for s, e in params):
            no_construct = True
            break
    return no_invariant, no_construct


def prepare(src):
    """Drop what this file redefines: imported functions, a shadowed DateTimeZone."""
    pure_names = set(_PURE_NAMES)
    constructs = CONSTRUCTS
    global_zone = False
    for m in _USE.finditer(src):
        for kind, local, source in _use_items(m.group(1)):
            if kind == 'function' and local in pure_names:
                pure_names.discard(local)
            if kind == '' and local == 'DateTimeZone':
                if source == 'DateTimeZone':
                    global_zone = True
                else:
                    constructs = ()
    if _OWN_ZONE.search(src):
        constructs = ()
    if _NAMESPACE.search(src) and not global_zone:
        constructs = ()
    no_invariant, no_construct = _hazards(src)
    if no_invariant:
        pure_names = set()
    if no_construct:
        constructs = ()
    if constructs == CONSTRUCTS and pure_names == _PURE_NAMES:
        return CONFIG
    functions = tuple(f for f in _FUNCTIONS if f[1] in pure_names)
    pure = _PURE if len(functions) == len(_FUNCTIONS) else Pure(methods=frozenset(), functions=functions)
    return replace(CONFIG, constructs=constructs, pure=pure)


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
