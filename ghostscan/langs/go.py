"""Go: compile once, hoist a pure loop invariant. Syntactic hypotheses only."""
from __future__ import annotations

from ..core import (CLOSE, OPEN, Lexer, Site, Spec, Tokens, eol_of, insert_offset, is_punct as _is,
                    name_at as _name, owners, rewrite, split_args as _split_args)

LANGUAGE = 'go'
EXTENSIONS = ('.go',)
SKIP_DIRS = ('vendor', 'testdata')
SPEC = Spec(
    line_comments=('//',),
    block_comments=(('/*', '*/', False),),
    char_literals=True,
    raw_backtick=True,
    operators=('<<=', '>>=', '&^=', '...', '&&', '||', '==', '!=', '<=', '>=', ':=', '<-', '++', '--',
               '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<', '>>', '&^'),
)
DECL_KW = frozenset({'package', 'import', 'func', 'var', 'const', 'type'})
STMT_KW = frozenset({'return', 'if', 'for', 'switch', 'select', 'go', 'defer', 'case', 'else', 'range',
                     'func', 'var', 'const', 'type', 'package', 'import', 'chan', 'map', 'break',
                     'continue', 'fallthrough', 'goto', 'struct', 'interface'})
END_KW = frozenset({'return', 'break', 'continue', 'fallthrough', 'goto'})
ASSIGN = frozenset({'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=', '&^='})
PURE = {
    'strings': frozenset({'ToLower', 'ToUpper', 'ToTitle', 'TrimSpace', 'Trim', 'TrimLeft', 'TrimRight',
                          'TrimPrefix', 'TrimSuffix'}),
    'utf8': frozenset({'RuneCountInString', 'ValidString'}),
    'strconv': frozenset({'Itoa', 'Quote'}),
}

FAMILIES = ('regex', 'invariant')
REASON_REGEX = ('Compile the same regular expression once. Go does not cache compiled patterns, so a '
                'package-level variable avoids compiling on every call; check startup cost and init order.')
REASON_INVARIANT = ('Candidate invariant. Check empty iterables, exceptions, type, mutation and side '
                    'effects before hoisting.')


def _go_body_brace(tk, j):
    """Index of the brace that opens a function body after its results, or None."""
    sig = tk.sig
    depth = 0
    for i in range(j, len(sig)):
        t = sig[i]
        if t.kind == 'name' and depth == 0 and t.text in DECL_KW:
            return None
        if t.kind != 'punct':
            continue
        x = t.text
        if x in ('(', '['):
            depth += 1
        elif x in (')', ']'):
            if depth == 0:
                return None
            depth -= 1
        elif x == '{':
            if depth == 0:
                p = sig[i - 1] if i else None
                if p is not None and p.kind == 'name' and p.text in ('struct', 'interface'):
                    depth += 1
                    continue
                return i
            depth += 1
        elif x == '}':
            if depth == 0:
                return None
            depth -= 1
        elif x == ';' and depth == 0:
            return None
    return None


def _go_loop_brace(tk, j):
    """Index of the brace that opens a for-loop body. None when the header is ambiguous."""
    sig = tk.sig
    depth = 0
    for i in range(j, len(sig)):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x in ('(', '['):
            depth += 1
        elif x in (')', ']'):
            if depth == 0:
                return None
            depth -= 1
        elif x == '{':
            if depth:
                depth += 1
                continue
            p = sig[i - 1] if i else None
            if p is not None and p.kind == 'name':
                if p.text == 'for':
                    return i
                if p.text in ('struct', 'interface'):
                    depth += 1
                    continue
                if i >= 2 and ((sig[i - 2].kind == 'punct' and sig[i - 2].text in (']', '*'))
                               or (sig[i - 2].kind == 'name' and sig[i - 2].text == 'map')):
                    depth += 1
                    continue
            elif p is not None and p.kind == 'punct':
                if p.text == ']':
                    op = tk.open_of.get(i - 1)
                    before = sig[op - 1] if op else None
                    if before is not None and ((before.kind == 'punct' and before.text == '[')
                                              or before.kind == 'number'):
                        depth += 1
                        continue
                elif p.text == ')':
                    op = tk.open_of.get(i - 1)
                    if not op or sig[op - 1].kind != 'name':
                        depth += 1
                        continue
            return i
        elif x == '}':
            if depth == 0:
                return None
            depth -= 1
        elif x == ';' and depth == 0:
            return None
    return None


def _lhs_scan(tk, i):
    """Root names on the left of the assignment at i, and the token that ends the statement before it."""
    sig = tk.sig
    names = []
    depth = 0
    j = i - 1
    while j >= 0:
        t = sig[j]
        # Go ends a statement at a line break after a name, literal, bracket or call.
        broken = '\n' in tk.src[t.end:sig[j + 1].start]
        if t.kind == 'punct':
            x = t.text
            if x in CLOSE:
                if depth == 0 and broken:
                    return names, x
                depth += 1
            elif x in OPEN:
                if depth == 0:
                    return names, 'open'
                depth -= 1
            elif depth == 0:
                if x in (',', '.', '*'):
                    pass
                elif x in ASSIGN or x == ':=':
                    return names, x
                else:
                    return names, x
        elif t.kind == 'name':
            if depth == 0:
                if t.text in STMT_KW or broken:
                    return names, t.text
                if not (j >= 1 and _is(tk, j - 1, '.')):
                    names.append((t.text, j))
        elif depth == 0:
            return names, 'other'
        j -= 1
    return names, 'start'


def _go_param_names(tk, a, b):
    sig = tk.sig
    out = []
    if b <= a:
        return out
    items = _split_args(tk, a, b)
    if items is None:
        return out
    typed = any(e - s > 1 for s, e in items)
    for s, e in items:
        t = sig[s]
        if t.kind == 'name' and t.text not in STMT_KW and (e - s > 1 or typed):
            out.append((t.text, s))
    return out


def _go_starts_statement(tk, i):
    if i <= 0:
        return True
    sig = tk.sig
    p = sig[i - 1]
    if p.kind == 'punct':
        if p.text in (';', '{', '}'):
            return True
        if p.text not in (')', ']', '++', '--'):
            return False
    elif p.kind == 'name':
        if p.text in END_KW:
            pass
        elif p.text in STMT_KW:
            return False
    elif p.kind not in ('number', 'string', 'char'):
        return False
    return '\n' in tk.src[p.end:sig[i].start]


class _File:
    def __init__(self, tk):
        self.tk = tk
        self.functions = []
        self.loops = []
        self.decls = {}
        self.writes = {}
        self.bound = set()
        self._scan()
        self.owner = owners(tk, self.functions)
        self.loop_owner = owners(tk, self.loops)
        for f in self.functions:
            f['top'] = self.owner[f['start']] is None and tk.col(f['start']) == 1

    def _decl(self, name, idx, kind, kw):
        self.decls.setdefault(name, []).append((idx, kind, kw))
        self.bound.add(name)

    def _write(self, name):
        self.writes[name] = self.writes.get(name, 0) + 1

    def _scan(self):
        tk = self.tk
        sig = tk.sig
        for i in range(len(sig)):
            t = sig[i]
            if t.kind == 'name':
                if t.text == 'func':
                    self._function(i)
                elif t.text == 'for':
                    self._loop(i)
                elif t.text in ('var', 'const'):
                    self._varconst(i)
                elif t.text == 'type' and _name(tk, i + 1):
                    self.bound.add(_name(tk, i + 1))
            elif t.kind == 'punct':
                if t.text == ':=':
                    for name, idx in _lhs_scan(tk, i)[0]:
                        self._decl(name, idx, 'short', None)
                elif t.text in ASSIGN:
                    names, boundary = _lhs_scan(tk, i)
                    if boundary not in ('var', 'const'):
                        for name, _ in names:
                            self._write(name)
                elif t.text in ('++', '--'):
                    if i >= 1 and sig[i - 1].kind == 'name':
                        self._write(sig[i - 1].text)
                elif t.text == '&':
                    self._addr(i)

    def _addr(self, i):
        tk = self.tk
        prev = tk.sig[i - 1] if i else None
        if prev is not None and (prev.kind in ('number', 'string', 'char') or _is(tk, i - 1, ')', ']', '}')
                                 or (prev.kind == 'name' and prev.text not in STMT_KW)):
            return
        name = _name(tk, i + 1)
        if name:
            self._write(name)

    def _function(self, i):
        tk = self.tk
        sig = tk.sig
        n = len(sig)
        j = i + 1
        name = None
        if sig[j].kind == 'name':
            name = sig[j].text
            self.bound.add(name)
            j += 1
            if _is(tk, j, '['):
                j = tk.closer(j) + 1
        if not _is(tk, j, '('):
            return
        close = tk.closer(j)
        if name is None and close + 2 < n and sig[close + 1].kind == 'name' and _is(tk, close + 2, '('):
            j = close + 2
            close = tk.closer(j)
            name = sig[j - 1].text
            self.bound.add(name)
        o = _go_body_brace(tk, close + 1)
        if o is None:
            return
        rs, re_ = close + 1, o
        if _is(tk, rs, '(') and tk.closer(rs) == o - 1:
            rs, re_ = rs + 1, o - 1
        for nm, idx in _go_param_names(tk, j + 1, close) + _go_param_names(tk, rs, re_):
            self._decl(nm, idx, 'param', idx)
        self.functions.append(dict(name=name or 'func literal', start=i, body=(o + 1, tk.closer(o)),
                                   top=False))

    def _loop(self, i):
        o = _go_loop_brace(tk=self.tk, j=i + 1)
        if o is None:
            return
        c = self.tk.closer(o)
        self.loops.append(dict(start=i, body=(o + 1, c), end=c))

    def _varconst(self, i):
        tk = self.tk
        sig = tk.sig
        n = len(sig)
        kw = sig[i].text
        if _is(tk, i + 1, '('):
            close = tk.closer(i + 1)
            depth = 0
            for k in range(i + 2, close):
                t = sig[k]
                if t.kind == 'punct':
                    if t.text in OPEN:
                        depth += 1
                    elif t.text in CLOSE:
                        depth -= 1
                elif t.kind == 'name' and depth == 0 and t.text not in STMT_KW:
                    before = sig[k - 1]
                    fresh = before.kind == 'punct' and before.text in (';', '(', '{', '}', ')', ',')
                    if not fresh and before.kind in ('name', 'number', 'string', 'char'):
                        fresh = ('\n' in tk.src[before.end:t.start] and before.text not in STMT_KW
                                 and not _is(tk, k - 2, '.'))
                    elif not fresh and _is(tk, k - 1, ')', ']', '}'):
                        fresh = '\n' in tk.src[before.end:t.start]
                    if fresh:
                        self._decl(t.text, k, kw, i)
            return
        j = i + 1
        while j < n and sig[j].kind == 'name' and sig[j].text not in STMT_KW:
            self._decl(sig[j].text, j, kw, i)
            j += 1
            if _is(tk, j, ','):
                j += 1
                continue
            break

    def stable_names(self, start):
        out = set()
        for name, entries in self.decls.items():
            if name == '_' or len(entries) != 1 or self.writes.get(name):
                continue
            idx, kind, kw = entries[0]
            if idx >= start:
                continue
            if kind == 'var' and kw is not None and self.owner[kw] is None and self.tk.col(kw) == 1:
                continue
            out.add(name)
        return out


def _regex_sites(tk, info):
    if 'regexp' in info.decls or info.writes.get('regexp'):
        return []
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for f in info.functions:
        if not f['top']:
            continue
        a, b = f['body']
        calls = []
        i = a
        while i < b:
            if (info.owner[i] is f and _name(tk, i) == 'regexp' and _is(tk, i + 1, '.')
                    and _name(tk, i + 2) == 'MustCompile' and _is(tk, i + 3, '(')):
                close = tk.closer(i + 3)
                args = _split_args(tk, i + 4, close)
                if (args and len(args) == 1 and args[0][1] - args[0][0] == 1
                        and sig[args[0][0]].kind == 'string'):
                    alias = '_ghost_rx_%d_%d' % (sig[i].line, tk.col(i))
                    if alias not in src:
                        line = 'var %s = regexp.MustCompile%s' % (alias, src[sig[i + 3].start:sig[close].end])
                        calls.append((i, close, alias, line))
                i = close + 1
                continue
            i += 1
        if not calls or len(calls) > 10:
            continue
        at = insert_offset(tk, f['start'])

        def build(subset):
            edits = [(sig[s].start, sig[c].end, alias) for s, c, alias, _ in subset]
            edits.append((at, at, ''.join(line + eol for _, _, _, line in subset) + eol))
            return rewrite(src, SPEC, edits)

        variants = {}
        whole = build(calls)
        if whole is not None:
            variants['pattern_all'] = whole
        if 1 < len(calls) <= 4:
            for call in calls:
                one = build([call])
                if one is not None:
                    variants['pattern_%d_%d' % (sig[call[0]].line, tk.col(call[0]))] = one
        if variants:
            out.append(Site(f['name'], sig[calls[0][0]].line, 'regex', REASON_REGEX, variants))
    return out


def _first_call(tk, info, fn, lp, stable):
    sig = tk.sig
    a, b = lp['body']
    for i in range(a, b):
        if info.owner[i] is not fn or info.loop_owner[i] is not lp:
            continue
        pkg = _name(tk, i)
        if pkg not in PURE or not _is(tk, i + 1, '.') or _name(tk, i + 2) not in PURE[pkg] \
                or not _is(tk, i + 3, '('):
            continue
        if pkg in info.decls or info.writes.get(pkg):
            continue
        close = tk.closer(i + 3)
        args = _split_args(tk, i + 4, close)
        if not args:
            continue
        ok = True
        for s, e in args:
            if e - s != 1:
                ok = False
                break
            t = sig[s]
            if t.kind in ('string', 'number', 'char'):
                continue
            if t.kind != 'name' or t.text not in stable:
                ok = False
                break
        if ok:
            return (i, close)
    return None


def _invariant_sites(tk, info):
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for lp in info.loops:
        i = lp['start']
        start = i
        prev = i - 1
        if prev >= 0 and _is(tk, prev, ':'):
            if prev >= 1 and sig[prev - 1].kind == 'name' and tk.at_line_start(sig[prev - 1].start):
                start = prev - 1
            else:
                continue
        elif not _go_starts_statement(tk, i):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        fn = info.owner[i]
        call = _first_call(tk, info, fn, lp, info.stable_names(i))
        if call is None:
            continue
        line = sig[start].line
        alias = '_ghost_invariant_%d' % line
        if alias in src:
            continue
        a, b = call
        at = tk.line_start(sig[start].start)
        edits = [(sig[a].start, sig[b].end, alias),
                 (at, at, '%s%s := %s%s' % (tk.indent(start), alias, src[sig[a].start:sig[b].end], eol))]
        new = rewrite(src, SPEC, edits)
        if new is not None:
            out.append(Site(fn['name'] if fn else 'package', line, 'invariant', REASON_INVARIANT,
                            {'invariant_%d' % line: new}))
    return out


def discover(src, path=''):
    tk = Tokens(src, Lexer(SPEC).lex(src))
    info = _File(tk)
    return sorted(_regex_sites(tk, info) + _invariant_sites(tk, info), key=lambda s: s.line)
