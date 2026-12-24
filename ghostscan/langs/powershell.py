"""PowerShell: lazy script-scope Regex, hoist a pure loop invariant.

Syntactic hypotheses only; the scanner never runs the source it reads.

The regex rule only rewrites `[regex]::new`, `[regex]::Match`, `[regex]::IsMatch`,
`[regex]::Replace` and `[regex]::Split` calls with a constant pattern literal inside a
function body. The declaration is a lazy script-scope initialiser placed at the top of
that function body (after a leading param block, if any).
"""
import re
from dataclasses import replace

from ..c_like import Lang, Pure, _enclosing_type_open, _type_word, make
from ..core import LexError, Site, Spec, eol_of, is_punct as _is, rewrite, split_args

_BASE_KEYWORDS = '''begin break catch class continue data do dynamicparam else elseif end enum exit
filter finally for foreach from function hidden if in inlinescript parallel param private process public
return sequence static switch throw trap try until using var while workflow'''.split()
KEYWORDS = frozenset(w for base in _BASE_KEYWORDS for w in (base, base.capitalize(), base.upper()))

CONTROL = frozenset('''if for while switch catch foreach try finally do trap begin process end data
dynamicparam inlinescript parallel sequence workflow'''.split())

# Operators that matter to the engine's assignment and increment/decrement analysis.
OPERATORS = ('>>=', '<<=', '??=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=',
             '++', '--', '::', '..', '??', '&&', '||', '<<', '>>')

_TYPE_LITERAL = re.compile(r'\[[A-Za-z_][A-Za-z0-9_.]*(?:\[\])?\]')


def _var_start(ch):
    """A character that can start a PowerShell variable name after `$`."""
    return bool(ch) and (ch.isalnum() or ch in '_?^$')


def _backtick_escape_end(src, j):
    """j is at a backtick; return the offset just past the escape.

    PowerShell 7 writes a Unicode code point as `u{HEX}; the braces belong to the
    escape and must not be read as block delimiters.
    """
    n = len(src)
    if j + 2 < n and src[j + 1] == 'u' and src[j + 2] == '{':
        end = src.find('}', j + 3)
        if end >= 0:
            return end + 1
    return min(j + 2, n)


def _skip_braced(src, j):
    """j is just past `${`; return the offset just past the closing `}`."""
    n = len(src)
    while j < n:
        c = src[j]
        if c == '`':
            j = _backtick_escape_end(src, j)
            continue
        if c == '}':
            return j + 1
        j += 1
    raise LexError('unterminated braced variable in string')


def _skip_subexpr(src, j):
    """j is just past `$(`; return the offset just past the matching `)`."""
    n = len(src)
    depth = 1
    while j < n:
        c = src[j]
        if c == '`':
            j += 2
            continue
        if c == "'":
            j, _ = _read_single(src, j)
            continue
        if c == '"':
            j, _ = _read_double(src, j)
            continue
        if c == '@' and j + 1 < n and src[j + 1] in '"\'':
            j, _ = _read_here(src, j)
            continue
        if c == '#':
            prev = src[j - 1] if j > 0 else ''
            if prev in ' \t\r\n;{}()|,=':
                end = src.find('\n', j)
                j = n if end < 0 else end
                continue
        if src.startswith('<#', j):
            end = src.find('#>', j + 2)
            if end < 0:
                raise LexError('unterminated comment in subexpression')
            j = end + 2
            continue
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise LexError('unterminated subexpression in string')


def _read_single(src, i):
    """A single-quoted string, with doubled quotes and line breaks."""
    j = i + 1
    n = len(src)
    while j < n:
        if src[j] == "'":
            if j + 1 < n and src[j + 1] == "'":
                j += 2
                continue
            return j + 1, 'string'
        j += 1
    raise LexError('unterminated string')


def _read_double(src, i):
    """A double-quoted string honouring backtick escapes, doubled quotes and `$()`."""
    j = i + 1
    n = len(src)
    interp = False
    while j < n:
        c = src[j]
        if c == '`':
            if j + 1 >= n:
                raise LexError('unterminated string')
            j += 2
            continue
        if c == '"':
            if j + 1 < n and src[j + 1] == '"':
                j += 2
                continue
            return j + 1, ('name' if interp else 'string')
        if c == '$':
            nxt = src[j + 1] if j + 1 < n else ''
            if nxt == '(':
                j = _skip_subexpr(src, j + 2)
                interp = True
                continue
            if nxt == '{':
                j = _skip_braced(src, j + 2)
                interp = True
                continue
            if _var_start(nxt):
                interp = True
        j += 1
    raise LexError('unterminated string')


def _read_here(src, i):
    """A here-string at `@'` or `@"`; closing marker must be at column zero."""
    quote = src[i + 1]
    j = i + 2
    n = len(src)
    while j < n and src[j] in ' \t':
        j += 1
    if j < n and src[j] == '\r':
        j += 1
    if j >= n or src[j] != '\n':
        raise LexError('malformed here-string')
    j += 1
    if quote == "'":
        while j < n:
            if (j == 0 or src[j - 1] == '\n') and src[j] == "'" and j + 1 < n and src[j + 1] == '@':
                return j + 2, 'string'
            j += 1
        raise LexError('unterminated here-string')
    interp = False
    while j < n:
        if (j == 0 or src[j - 1] == '\n') and src[j] == '"' and j + 1 < n and src[j + 1] == '@':
            return j + 2, ('name' if interp else 'string')
        c = src[j]
        if c == '`':
            if j + 1 >= n:
                raise LexError('unterminated here-string')
            j += 2
            continue
        if c == '$':
            nxt = src[j + 1] if j + 1 < n else ''
            if nxt == '(':
                j = _skip_subexpr(src, j + 2)
                interp = True
                continue
            if nxt == '{':
                j = _skip_braced(src, j + 2)
                interp = True
                continue
            if _var_start(nxt):
                interp = True
        j += 1
    raise LexError('unterminated here-string')


def ps_string(src, i):
    """Single-quoted, double-quoted and here-string literals.

    An expandable string (one whose value depends on variables or a subexpression) is
    returned as kind 'name' so the engine never mistakes it for a constant literal.
    """
    c = src[i]
    if c == "'":
        return _read_single(src, i)
    if c == '"':
        return _read_double(src, i)
    if c == '@' and i + 1 < len(src) and src[i + 1] in '"\'':
        return _read_here(src, i)
    return None


def braced_var(src, i):
    """`${name}` variable reference, read as one name token."""
    if not src.startswith('${', i):
        return None
    j = i + 2
    n = len(src)
    while j < n:
        c = src[j]
        if c == '`':
            j = _backtick_escape_end(src, j)
            continue
        if c == '}':
            return j + 1, 'name'
        if c in '\r\n':
            raise LexError('unterminated braced variable')
        j += 1
    raise LexError('unterminated braced variable')


def type_literal(src, i):
    """`[name]` before `::` (a name token) or before `$` (a cast/parameter type)."""
    if src[i] != '[':
        return None
    m = _TYPE_LITERAL.match(src, i)
    if m is None:
        return None
    end = m.end()
    j = end
    n = len(src)
    while j < n and src[j] in ' \t':
        j += 1
    if src.startswith('::', j):
        return end, 'name'
    if j < n and src[j] == '$':
        return end, 'char'
    return None


def backtick_escape(src, i):
    """A backtick escape outside strings, including a continued line."""
    if src[i] != '`':
        return None
    j = i + 1
    n = len(src)
    if j >= n:
        raise LexError('dangling backtick')
    if src[j] == 'u' and j + 1 < n and src[j + 1] == '{':
        end = src.find('}', j + 2)
        if end >= 0:
            return end + 1, 'char'
    if src[j] == '\r' and j + 1 < n and src[j + 1] == '\n':
        j += 2
    else:
        j += 1
    return j, 'char'


_FUNC_NAME = re.compile(r'(?:[^\W\d]|_)[\w:-]*')


def function_name(src, i):
    """A possibly hyphenated function name directly after function or filter."""
    c = src[i]
    if not (c == '_' or c.isalpha()):
        return None
    j = i - 1
    while j >= 0 and src[j] in ' \t':
        j -= 1
    if j < 0:
        return None
    k = j
    while k >= 0 and (src[k].isalnum() or src[k] in '_-'):
        k -= 1
    if k >= 0 and src[k] not in ' \t\r\n;{}()':
        return None
    if src[k + 1:j + 1].lower() not in ('function', 'filter'):
        return None
    m = _FUNC_NAME.match(src, i)
    if m is None:
        return None
    return m.end(), 'name'


SPEC = Spec(
    line_comments=('#',),
    block_comments=(('<#', '#>', False),),
    char_literals=False,
    name_start='_$',
    name_part='_$',
    operators=OPERATORS,
    specials=(ps_string, braced_var, type_literal, backtick_escape, function_name),
)

_REASON = ('Create the same Regex once in script scope with a lazy initialiser instead of on every '
           'call. A .NET Regex is immutable for matching, so one instance per script scope is safe '
           'even though the script variable is shared, and the static methods already use a small '
           'process-wide cache anyway; check first-call start-up cost and an invalid pattern now '
           'failing when the first function call runs.')

_REASON_INVARIANT = ('Candidate invariant: the call only reads its argument and no assignment in '
                     'the file changes that variable, so it can run before the loop. Check null '
                     'values, exceptions on the first iteration, that the loop may run zero times, '
                     'that the receiver really has a pure ToLower, ToUpper, Trim or ToString, and '
                     'that the current culture or an object state cannot change the result.')

_MATH = (('Abs', 1, 1), ('Floor', 1, 1), ('Ceiling', 1, 1), ('Round', 1, 2),
         ('Max', 2, 2), ('Min', 2, 2))
_MATH_ARGS = {'abs': (1, 1), 'floor': (1, 1), 'ceiling': (1, 1), 'round': (1, 2),
              'max': (2, 2), 'min': (2, 2)}
_BASE_METHODS = frozenset({'ToLower', 'ToUpper', 'Trim', 'ToString'})
_QUALIFIERS = ('.', '::', '->', '?.')


CONFIG = Lang(
    code='powershell', name='PowerShell', extensions=('.ps1', '.psm1'), spec=SPEC, keywords=KEYWORDS,
    function_keywords=('function', 'filter'), keyword_no_parens=True, method_style=True,
    param_style='sigil', sigil='$', implicit_locals=True,
    loop_keywords=('while', 'for'), foreach=('foreach',), loop_parens=True,
    mutation_via_call=True, member_write_unstable=True, asi=True, control=CONTROL,
    type_keywords=frozenset({'class', 'enum'}),
    assign_ops=frozenset({'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=',
                         '>>>=', '??='}),
    pure=Pure(methods=_BASE_METHODS, functions=tuple(
        [('[int]', 'Parse', 1, 1), ('[double]', 'Parse', 1, 1)]
        + [('[math]', name, lo, hi) for name, lo, hi in _MATH])),
    inv_decl='${alias} = {expr}',
    reason_invariant=_REASON_INVARIANT,
)

_METHOD_USE = re.compile(r'\.\s*(ToLower|ToUpper|Trim|ToString)\b', re.I)
_TYPE_DECL = re.compile(r'(?i)\b(?:class|enum)\s+([A-Za-z_]\w*)')
_DO_BLOCK = re.compile(r'(?i)\bdo\s*\{')
_MULTI_ASSIGN = re.compile(r'(?i)\$[A-Za-z_]\w*(?:\s*,\s*\$[A-Za-z_]\w*)+\s*[-+*/%]?=')


def _declared_types(src):
    return {m.group(1).lower() for m in _TYPE_DECL.finditer(src)}


def _pure_rules(src):
    declared = _declared_types(src)
    methods = set(_BASE_METHODS)
    for m in _METHOD_USE.finditer(src):
        methods.add(m.group(1).lower())
    return frozenset(m.lower() for m in methods), declared


def _risky_loop_write(src):
    """Multi-assignment, which the engine's single-root write scan does not cover."""
    return bool(_MULTI_ASSIGN.search(src))


def prepare(src):
    """Disable the engine's invariant pass (its expansion drops the `$` sigil)."""
    cfg = replace(CONFIG, pure=None)
    if _DO_BLOCK.search(src):
        cfg = replace(cfg, loop_keywords=('for',))
    return cfg


def _in_ghost_declaration(tk, k):
    sig = tk.sig
    for j in range(k - 1, max(-1, k - 40), -1):
        t = sig[j]
        if t.kind == 'punct' and t.text in (';', '{', '}'):
            return False
        if t.kind == 'name' and '_ghost_' in t.text:
            return True
    return False


def _in_type_body(tk, cfg, idx):
    """True when token idx sits directly inside a class or enum body."""
    brace = _enclosing_type_open(tk, idx)
    if brace <= 0 or not _is(tk, brace, '{'):
        return False
    return _type_word(tk.sig, brace, cfg) is not None


def _match_call(tk, cfg, i, scoped=False):
    sig = tk.sig
    if not (sig[i].kind == 'name' and sig[i].text.lower() == '[regex]'):
        return None
    if not _is(tk, i + 1, '::') or i + 2 >= len(sig) or sig[i + 2].kind != 'name':
        return None
    method = sig[i + 2].text.lower()
    if method not in ('new', 'match', 'ismatch', 'replace', 'split'):
        return None
    if not _is(tk, i + 3, '('):
        return None
    close = tk.closer(i + 3)
    args = split_args(tk, i + 4, close)
    if not args:
        return None
    if method == 'new':
        if len(args) != 1:
            return None
        pat = 0
    elif method == 'replace':
        if len(args) != 3:
            return None
        pat = 1
    else:
        if len(args) != 2:
            return None
        pat = 1
    ps, pe = args[pat]
    if pe - ps != 1 or sig[ps].kind != 'string':
        return None
    if _in_ghost_declaration(tk, i):
        return None
    line = sig[i].line
    col = tk.col(i)
    alias = cfg.alias.format(kind='rx', KIND='RX', line=line, col=col)
    if alias in tk.src:
        return None
    texts = [tk.text(s, e - 1) if e > s else '' for s, e in args]
    var = ('$script:' if scoped else '$') + alias
    if method == 'new':
        repl = var
    elif method == 'match':
        repl = '%s.Match(%s)' % (var, texts[0])
    elif method == 'ismatch':
        repl = '%s.IsMatch(%s)' % (var, texts[0])
    elif method == 'replace':
        repl = '%s.Replace(%s, %s)' % (var, texts[0], texts[2])
    else:
        repl = '%s.Split(%s)' % (var, texts[0])
    decl = 'if ($null -eq $script:%s) { $script:%s = [regex]::new(%s) }' % (
        alias, alias, sig[ps].text)
    return dict(start=i, end=close, alias=alias, repl=repl, decl=decl, line=line, col=col)


def _body_param(tk, f):
    """(param_open, param_close, skip) for the leading attributes and param block of a body."""
    sig = tk.sig
    a, b = f['body']
    i = a
    had_attr = False
    while i < b and _is(tk, i, '['):
        had_attr = True
        i = tk.closer(i) + 1
    op = close = None
    if i < b and sig[i].kind == 'name' and sig[i].text.lower() == 'param' and _is(tk, i + 1, '('):
        op = i + 1
        close = tk.closer(op)
        i = close + 1
    elif had_attr:
        return None, None, True
    j = i
    while j < b and _is(tk, j, ';'):
        j += 1
    return op, close, False


def _named_blocks(tk, start, end):
    """Direct named blocks of an advanced function body, in source order."""
    sig = tk.sig
    names = ('begin', 'process', 'end', 'dynamicparam', 'clean')
    blocks = []
    i = start
    while i < end and _is(tk, i, ';'):
        i += 1
    while i < end and sig[i].kind == 'name' and sig[i].text.lower() in names \
            and _is(tk, i + 1, '{'):
        open_i = i + 1
        close_i = tk.closer(open_i)
        blocks.append({'name': sig[i].text.lower(), 'start': i, 'open': open_i, 'close': close_i})
        i = close_i + 1
        while i < end and _is(tk, i, ';'):
            i += 1
    return blocks


def _block_params(tk, f):
    """Names declared in a leading param(...) block of f."""
    op, close, skip = _body_param(tk, f)
    if skip or op is None:
        return []
    sig = tk.sig
    args = split_args(tk, op + 1, close)
    if not args:
        return []
    out = []
    for s, e in args:
        depth = 0
        for k in range(s, e):
            t = sig[k]
            if t.kind == 'punct':
                if t.text in ('(', '[', '{'):
                    depth += 1
                elif t.text in (')', ']', '}'):
                    depth -= 1
                elif depth == 0 and t.text == '=':
                    break
            elif depth == 0 and t.kind == 'name' and t.text.startswith('$') and t.text != '$':
                out.append(t.text)
                break
    return out


def _regex_sites(tk, info, cfg):
    sig = tk.sig
    src = tk.src
    if 'regex' in _declared_types(src):
        return []
    eol = eol_of(src)
    out = []
    for f in info.functions:
        if info.owner[f['start']] is not None:
            continue
        a, b = f['body']
        op, close, skip = _body_param(tk, f)
        if skip:
            continue
        scoped = _in_type_body(tk, cfg, f['start'])
        scan = close + 1 if close is not None else a
        blocks = _named_blocks(tk, scan, b)
        calls = []
        i = scan
        while i < b:
            hit = _match_call(tk, cfg, i, scoped) if info.owner[i] is f else None
            if hit is None:
                i += 1
                continue
            blk = None
            for candidate in blocks:
                if candidate['open'] < hit['start'] < candidate['close']:
                    blk = candidate
                    break
            if blocks and blk is None:
                i = hit['end'] + 1
                continue
            hit['block'] = blk
            calls.append(hit)
            i = hit['end'] + 1
        if not calls or len(calls) > 10:
            continue
        first = scan
        while first < b and info.owner[first] is not f:
            first += 1

        def place(block):
            if block is not None:
                pos = sig[block['open']].end
                nl = src.find('\n', pos)
                if nl < 0 or src[pos:nl].strip():
                    return None
                at_i = nl + 1
                inner = block['open'] + 1
                if inner < block['close'] and tk.at_line_start(sig[inner].start):
                    ind = tk.indent(inner)
                else:
                    ind = tk.indent(block['start']) + '    '
                return at_i, ind
            if close is not None:
                pos = sig[close].end
                nl = src.find('\n', pos)
                if nl < 0:
                    return None
                at_i = nl + 1
            else:
                pos = sig[f['body_open']].end
                if src[pos:pos + 2] == '\r\n':
                    at_i = pos + 2
                elif src[pos:pos + 1] == '\n':
                    at_i = pos + 1
                else:
                    at_i = pos
            if first < b and tk.at_line_start(sig[first].start):
                ind = tk.indent(first)
            else:
                ind = tk.indent(f['start']) + '    '
            return at_i, ind

        def build(subset):
            edits = [(sig[c['start']].start, sig[c['end']].end, c['repl']) for c in subset]
            groups = []
            seen = {}
            for c in subset:
                blk = c['block']
                key = blk['open'] if blk is not None else None
                if key not in seen:
                    seen[key] = len(groups)
                    groups.append([blk, []])
                groups[seen[key]][1].append(c)
            for blk, members in groups:
                spot = place(blk)
                if spot is None:
                    return None
                at_i, ind = spot
                text = ''.join(ind + c['decl'] + eol for c in members)
                edits.append((at_i, at_i, text))
            return rewrite(src, cfg.spec, edits)

        variants = {}
        whole = build(calls)
        if whole is not None:
            variants['pattern_all'] = whole
        if 1 < len(calls) <= 4:
            for c in calls:
                one = build([c])
                if one is not None:
                    variants['pattern_%d_%d' % (c['line'], c['col'])] = one
        if variants:
            out.append(Site(f['name'], calls[0]['line'], 'regex', _REASON, variants))
    return out


def _pure_method(tk, i, stable, methods):
    sig = tk.sig
    if sig[i].kind != 'name' or sig[i].text.lower() not in methods:
        return None
    if not _is(tk, i + 1, '(') or not _is(tk, i + 2, ')'):
        return None
    if not _is(tk, i - 1, '.', '->', '::'):
        return None
    k = i - 2
    if k < 0 or sig[k].kind != 'name' or (k >= 1 and _is(tk, k - 1, *_QUALIFIERS)):
        return None
    if k >= 2 and _is(tk, k - 1, ':') and sig[k - 2].kind == 'name' and sig[k - 2].text.startswith('$'):
        return None
    if sig[k].text not in stable:
        return None
    return (k, i + 2, (sig[k].text,), None)


def _pure_function(tk, info, i, stable, declared):
    sig = tk.sig
    if sig[i].kind != 'name':
        return None
    pkg = sig[i].text.lower()
    if pkg not in ('[int]', '[double]', '[math]'):
        return None
    base = pkg[1:-1]
    if base in declared:
        return None
    if not _is(tk, i + 1, '::') or i + 2 >= len(sig) or sig[i + 2].kind != 'name':
        return None
    fname = sig[i + 2].text.lower()
    if base in ('int', 'double'):
        if fname != 'parse':
            return None
        lo = hi = 1
    else:
        if fname not in _MATH_ARGS:
            return None
        lo, hi = _MATH_ARGS[fname]
    if not _is(tk, i + 3, '('):
        return None
    if sig[i].text in info.decls or info.writes.get(sig[i].text):
        return None
    if base in info.type_names:
        return None
    close = tk.closer(i + 3)
    args = split_args(tk, i + 4, close)
    if args is None or not lo <= len(args) <= hi:
        return None
    names = []
    for s, e in args:
        if e - s != 1:
            return None
        x = sig[s]
        if x.kind in ('string', 'number', 'char'):
            continue
        if x.kind == 'name' and x.text in stable:
            names.append(x.text)
            continue
        return None
    return (i, close, tuple(names), None)


def _first_call(tk, info, lp, stable, methods, declared):
    a, b = lp['body']
    for i in range(a, b):
        if tk.sig[i].kind != 'name':
            continue
        got = (_pure_method(tk, i, stable, methods)
               or _pure_function(tk, info, i, stable, declared))
        if got is None:
            continue
        if info.risky_outside(got[2], got[0], got[1]):
            continue
        return got
    return None


def _stmt_start(tk, i, lang):
    if i <= 0:
        return True
    sig = tk.sig
    p = sig[i - 1]
    if p.kind == 'punct':
        if p.text in (';', '{', '}'):
            return True
        if p.text == ':':
            return i >= 2 and sig[i - 2].kind == 'name' and sig[i - 2].text.lower() in (
                'public', 'private', 'protected', 'internal', 'case', 'default')
        if not lang.asi or p.text not in (')', ']', '++', '--'):
            return False
    elif p.kind == 'name':
        if p.text in lang.keywords or p.text.lower() in lang.keywords or not lang.asi:
            return False
    elif p.kind not in ('number', 'string', 'char') or not lang.asi:
        return False
    return '\n' in tk.src[p.end:sig[i].start]


def _loop_var(tk, lp):
    """The variable bound by a foreach header, if the loop is a foreach."""
    sig = tk.sig
    i = lp['start']
    if sig[i].text.lower() != 'foreach':
        return None
    j = i + 1
    if not _is(tk, j, '('):
        return None
    for k in range(j + 1, tk.closer(j)):
        t = sig[k]
        if t.kind == 'name' and t.text.startswith('$') and t.text != '$':
            return t.text
    return None


def _invariant_sites(tk, info, cfg):
    src = tk.src
    if _risky_loop_write(src):
        return []
    methods, declared = _pure_rules(src)
    sig = tk.sig
    eol = eol_of(src)
    out = []
    for lp in info.loops:
        i = lp['start']
        start = i
        prev = i - 1
        if (prev >= 1 and _is(tk, prev, ':') and sig[prev - 1].kind == 'name'
                and tk.at_line_start(sig[prev - 1].start)
                and sig[prev - 1].text.lower() not in ('case', 'default', 'public', 'private', 'protected')):
            start = prev - 1
        elif not _stmt_start(tk, i, cfg):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        stable = set(info.stable_names(i))
        lv = _loop_var(tk, lp)
        if lv is not None:
            stable.discard(lv)
        fn = info.owner[i]
        if fn is not None:
            for name in _block_params(tk, fn):
                if name not in info.decls and not info.writes.get(name):
                    stable.add(name)
        if not stable:
            continue
        call = _first_call(tk, info, lp, stable, methods, declared)
        if call is None:
            continue
        line = sig[start].line
        alias = '_ghost_invariant_%d' % line
        if alias in src:
            continue
        a, b = call[0], call[1]
        decl = cfg.inv_decl.format(alias=alias, expr=src[sig[a].start:sig[b].end])
        at = tk.line_start(sig[start].start)
        edits = [(sig[a].start, sig[b].end, '$' + alias),
                 (at, at, tk.indent(start) + decl + eol)]
        new = rewrite(src, cfg.spec, edits)
        if new is not None:
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant', cfg.reason_invariant,
                            {'invariant_%d' % line: new}))
    return out


def _extra(tk, info, cfg):
    return _regex_sites(tk, info, cfg) + _invariant_sites(tk, info, cfg)


_PACK = make(CONFIG, prepare=prepare, extra=_extra)
FAMILIES = ('regex', 'invariant')
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.SPEC, _PACK.discover)
