"""Scala: compile a literal Regex once, hoist a pure loop invariant.

Covered:
- `new Regex("literal")` inside a `def` with a block body, written with one
  string literal (plain, triple-quoted, or without interpolation). The result is
  an immutable, thread-safe Regex, so it becomes a private val of the class,
  object or trait, a package-level val at file scope, or a local val for a
  nested def. Files without a plain leading header import of
  scala.util.matching.Regex, files with any later or nested import or export,
  and files that declare their own Regex, use quote syntax or a collective
  `extension(...)` are left alone, because the name or insertion point cannot
  be trusted.
- a no-argument pure call on a stable name inside a loop: the facade methods
  toLowerCase, toUpperCase, trim, length, size, isEmpty, toInt, toLong and
  toDouble, written either as `name.m()` or, as is idiomatic for Scala
  selectors, without parentheses (`name.trim`, `name.toInt`). An explicitly
  eta-expanded selection (`name.trim _`) is not moved.

Not covered: indentation-based (braceless) syntax (a file with a braceless
loop header is skipped by the invariant rule), expression-bodied defs, class
field initialisers, `new Regex` with more than one constructor argument,
qualified `new scala.util.matching.Regex(...)`, and method selections with
arguments. Scala 3 quoted identifiers (`'x`) are tokenized as punctuation but
no rule looks inside them, and non-ASCII operator characters (such as `∙`) are
rejected by the shared lexer, so those files are skipped with a LexError.
"""
from __future__ import annotations

import re
from dataclasses import replace

from ..c_like import Construct, Lang, Pure, _first_call, _stmt_start, make
from ..core import (LexError, Lexer, Site, Spec, StructureError, Tokens, eol_of, is_punct, rewrite)

KEYWORDS = frozenset('''abstract case catch class def do else enum export extends false final
finally for forSome given if implicit import lazy match new null object override package private
protected return sealed super then this throw trait true try type val var while with yield _'''.split())

HEADER = frozenset({'package', 'import', 'export'})

SCALA_OPERATORS = ('>>>=', '<<=', '>>=', '===', '!==', '?=>', '=>>', '=:=', '>>>', '++=', '--=',
                   '=>', '<-', '<:', '>:', '<%', '::', '++', '--', '+=', '-=', '*=', '/=', '%=',
                   '&=', '|=', '^=', '<<', '>>', '&&', '||', '==', '!=', '<=', '>=', '->', '?.')


def _ident_char(c):
    return c.isalnum() or c in '_$'


def _skip_block_comment(src, k):
    """Scala block comments nest."""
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
        if src.startswith('//', k):
            end = src.find('\n', k)
            k = n if end < 0 else end
            continue
        if src.startswith('/*', k):
            k = _skip_block_comment(src, k)
            continue
        if c == '"':
            k = _read_string(src, k, True)[0]
            continue
        if c == "'":
            end = _char_end(src, k)
            k = end if end is not None else k + 1
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    raise LexError('unterminated string interpolation')


def _char_end(src, i):
    """End of an ordinary Scala char literal at i, or None when it is not one."""
    n = len(src)
    j = i + 1
    if j >= n:
        return None
    if src[j] == '\\':
        j += 1
        if j < n and src[j] in 'xuU':
            j += 1
            while j < n and src[j].isalnum():
                j += 1
        elif j < n and src[j].isdigit():
            while j < n and src[j].isalnum():
                j += 1
        else:
            j += 1
    else:
        j += 1
    return j + 1 if j < n and src[j] == "'" else None


def _read_string(src, i, interp):
    """A Scala double-quoted or triple-quoted string at i. Returns (end, kind).

    A string written right after an identifier is an interpolated string
    (`s"...$x..."`), already marked by the caller as not a plain literal;
    here the brace of an interpolation is skipped so quotes and braces inside
    it are read as part of the same token.
    """
    n = len(src)
    if src.startswith('"""', i):
        end = src.find('"""', i + 3)
        while end >= 0 and src[end + 3:end + 4] == '"':
            # a run of four or more quotes: the last three close the string
            end = src.find('"""', end + 1)
        if end < 0:
            raise LexError('unterminated triple-quoted string')
        return end + 3, 'interp' if interp else 'string'
    k = i + 1
    while k < n:
        c = src[k]
        if c == '\\':
            k += 2
            continue
        if c == '"':
            return k + 1, 'interp' if interp else 'string'
        if c == '\n':
            raise LexError('unterminated string')
        if interp and c == '$' and k + 1 < n:
            nxt = src[k + 1]
            if nxt == '{':
                k = _skip_interp(src, k + 2)
                continue
            if nxt == '_' or nxt.isalpha():
                k += 2
                while k < n and _ident_char(src[k]):
                    k += 1
                continue
        k += 1
    raise LexError('unterminated string')


def scala_string(src, i):
    """Specials hook: every Scala string form, plus `'{ ` and `'[ ` quotes."""
    c = src[i]
    if c == '"':
        prefixed = i > 0 and _ident_char(src[i - 1])
        return _read_string(src, i, prefixed)
    if (c.isalpha() or c == '_') and i + 1 < len(src) and src[i + 1] == '"':
        # a one-letter interpolator prefix such as s"..." or f"..."
        end, _ = _read_string(src, i + 1, True)
        return end, 'interp'
    if c == "'" and i + 1 < len(src):
        nxt = src[i + 1]
        if nxt in ('{', '[') and src[i + 2:i + 3] != "'":
            return i + 1, 'punct'
        if (nxt.isalpha() or nxt == '_') and src[i + 2:i + 3] != "'":
            # a quoted identifier such as 'x in a macro; a char literal 'x' has its closing quote
            return i + 1, 'punct'
    return None


def backtick(src, i):
    """A backtick-quoted name is one name token."""
    if src[i] != '`':
        return None
    end = src.find('`', i + 1)
    if end < 0:
        raise LexError('unterminated quoted name at line %d' % (src.count('\n', 0, i) + 1))
    return end + 1, 'name'


SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', True),), char_literals=True,
            name_start='_$', name_part='_$', operators=SCALA_OPERATORS,
            specials=(scala_string, backtick))

_MEMBER = 'private val {alias} = new Regex({args})'
_TOP = 'private val {alias} = new Regex({args})'
_LOCAL = 'val {alias} = new Regex({args})'
_REGEX_REASON = ('Build the same Regex once. Regex is immutable and thread-safe, so a shared val '
                 'returns the same results without rebuilding the pattern on every call; check start-up '
                 'cost and initialisation order, since an invalid pattern now fails when the val is '
                 'initialised rather than at the first call.')
_INVARIANT_REASON = ('Move the same pure no-argument call before the loop. Nothing in this file '
                     'reassigns the receiver and these Scala library methods only read it; check null '
                     'receivers, locale, and exceptions, which now happen before the loop even when it '
                     'runs zero times.')

CONSTRUCTS = (
    Construct('regex', 'rx', (('new', 'Regex'),), _MEMBER, _REGEX_REASON, decl_top=_TOP,
              local_decl=_LOCAL, arg_counts=(1,)),
)

CONFIG = Lang(
    code='scala', name='Scala', extensions=('.scala',), spec=SPEC, keywords=KEYWORDS,
    control=frozenset({'if', 'for', 'while', 'catch', 'do', 'try', 'else', 'match'}),
    function_keywords=('def',),
    header_keywords=HEADER,
    allow_eq_before_body=True, brace_same_line=True,
    do_keyword=None,
    decl_keywords=('val', 'var'),
    param_style='name_colon',
    for_in=True, loop_parens=True, asi=True,
    incdec=frozenset(),
    assign_ops=frozenset({'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=', '>>>=',
                          '++=', '--='}),
    mutation_via_call=True, member_write_unstable=True,
    type_keywords=frozenset({'class', 'object', 'trait', 'enum'}),
    constructs=CONSTRUCTS,
    pure=Pure(methods=frozenset({'toLowerCase', 'toUpperCase', 'trim', 'length', 'size', 'isEmpty',
                                 'toInt', 'toLong', 'toDouble'})),
    inv_decl='val {alias} = {expr}',
    reason_invariant=_INVARIANT_REASON,
)

_LOOP_LINE = re.compile(r'^\s*(?:for|while)\b(.*)$')


def _hazardous_loop(src):
    """True when a for or while header has no brace body on its own line.

    With braceless or single-statement loops the engine cannot tell which brace
    belongs to the loop and could attach a later block from another scope.
    """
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


def _binds_regex(texts):
    """Tokens after `import` bind Regex when they select matching.Regex or matching._/*."""
    for k, t in enumerate(texts):
        if t == 'matching' and k + 2 < len(texts) and texts[k + 1] == '.' \
                and texts[k + 2] in ('Regex', '_', '*'):
            nxt = texts[k + 3:k + 5]
            if nxt[:1] in (['=>'], ['as']):
                return False
            return True
    return False


def _header_state(toks):
    """(safe, bound): the leading package/import/export lines are simple and bind Regex."""
    n = len(toks)
    i = 0
    bound = False
    while i < n and toks[i].kind == 'name' and toks[i].text in HEADER:
        line = toks[i].line
        j = i
        while j < n and toks[j].line == line:
            j += 1
        texts = [t.text for t in toks[i:j]]
        if '{' in texts or '}' in texts:
            return False, False
        if texts[0] == 'package' and texts[-1] == ':':
            return False, False
        if texts[0] == 'import' and _binds_regex(texts[1:]):
            bound = True
        i = j
    for k in range(i, n):
        if toks[k].kind == 'name' and toks[k].text in ('import', 'export'):
            # a nested or mid-file import may shadow Regex or sit in another scope
            return False, False
    return True, bound


def _declares_regex(toks):
    words = ('class', 'object', 'trait', 'enum', 'type', 'val', 'var', 'def')
    for k in range(1, len(toks)):
        if toks[k].kind == 'name' and toks[k].text == 'Regex' and toks[k - 1].kind == 'name' \
                and toks[k - 1].text in words:
            return True
    return False


def is_punct_tok(toks, k, text):
    return 0 <= k < len(toks) and toks[k].kind == 'punct' and toks[k].text == text


def prepare(src):
    """Drop the Regex rule where the name or the insertion point cannot be trusted."""
    cfg = CONFIG
    toks = _significant(src)
    if toks is not None:
        safe, bound = _header_state(toks)
        if (not safe or not bound or _declares_regex(toks)
                or any(t.kind == 'punct' and t.text == "'" for t in toks)
                or any(t.kind == 'name' and t.text == 'extension' and is_punct_tok(toks, k + 1, '(')
                       for k, t in enumerate(toks))):
            cfg = replace(cfg, constructs=())
    if _hazardous_loop(src):
        cfg = replace(cfg, pure=None)
    return cfg


def _function_expected(tk, r):
    """True when the selection after r initialises a val or var declared with a function type.

    There `name.trim` is eta-expanded into a function value, not applied, so
    moving it would change its type.
    """
    sig = tk.sig
    eq = arrow = False
    depth = 0
    for j in range(r - 1, max(-1, r - 41), -1):
        t = sig[j]
        if t.kind == 'punct':
            x = t.text
            if x in (')', ']'):
                depth += 1
            elif x in ('(', '['):
                if depth == 0:
                    return False
                depth -= 1
            elif depth == 0:
                if x in (';', '{', '}'):
                    return False
                if x == '=':
                    eq = True
                elif x == '=>' and eq:
                    arrow = True
                elif x == ':' and eq and arrow:
                    return True
        elif depth == 0 and t.kind == 'name' and t.text in ('return', 'if', 'while', 'for'):
            return False
    return False


def _parenless_sites(tk, info, cfg):
    """Hoist `name.selector` without parentheses, which the engine's rule never matches.

    A selection whose receiver appears as a call argument or as the receiver of
    a called method elsewhere in the file is not moved, and neither is an
    explicitly eta-expanded selection (`name.trim _`).
    """
    if cfg.pure is None or not cfg.pure.methods:
        return []
    methods = cfg.pure.methods
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for lp in info.loops:
        i = lp['start']
        start = i
        prev = i - 1
        if (prev >= 1 and is_punct(tk, prev, ':') and sig[prev - 1].kind == 'name'
                and tk.at_line_start(sig[prev - 1].start)
                and sig[prev - 1].text not in ('case', 'default', 'public', 'private', 'protected')):
            start = prev - 1
        elif not _stmt_start(tk, i, cfg):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        if _first_call(tk, cfg, info, lp) is not None:
            continue
        stable = info.stable_names(lp['start'])
        if not stable:
            continue
        a, b = lp['body']
        got = None
        for k in range(a, b):
            t = sig[k]
            if t.kind != 'name' or t.text not in methods or t.text in cfg.keywords:
                continue
            if is_punct(tk, k + 1, '(', '['):
                continue
            if k + 1 < len(sig) and sig[k + 1].kind == 'name' and sig[k + 1].text == '_':
                continue
            if not is_punct(tk, k - 1, '.', '->'):
                continue
            r = k - 2
            if r < 0 or sig[r].kind != 'name' or sig[r].text not in stable:
                continue
            if r >= 1 and is_punct(tk, r - 1, '.', '::', '->', '?.'):
                continue
            if info.risky_outside((sig[r].text,), r, k) or _function_expected(tk, r):
                continue
            got = (r, k)
            break
        if got is None:
            continue
        line = sig[start].line
        alias = '_ghost_invariant_%d' % line
        if alias in src:
            continue
        r, k = got
        at = tk.line_start(sig[start].start)
        edits = [(sig[r].start, sig[k].end, alias),
                 (at, at, tk.indent(start) + cfg.inv_decl.format(
                     alias=alias, expr=src[sig[r].start:sig[k].end]) + eol)]
        new = rewrite(src, cfg.spec, edits)
        if new is not None:
            fn = info.owner[i]
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant', cfg.reason_invariant,
                            {'invariant_%d' % line: new}))
    return out


_PACK = make(CONFIG, prepare=prepare, extra=_parenless_sites)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
