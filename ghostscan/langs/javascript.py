"""JavaScript and TypeScript: construct once, hoist a pure loop invariant.

Every check is syntactic. A suggestion is a hypothesis for a workload the
scanner has never run, so each site stays needs_workload.
"""
from __future__ import annotations

from ..core import (CLOSE, OPEN, Lexer, Site, Spec, Tokens, eol_of, insert_offset, is_punct as _is,
                    name_at as _name, owners, rewrite, split_args as _split_args, statement_end,
                    statement_start, toplevel_statement_start)

LANGUAGE = 'javascript'
EXTENSIONS = ('.js', '.mjs', '.cjs', '.ts', '.mts', '.cts', '.jsx', '.tsx')
SKIP_DIRS = ('coverage', '.next', '.nuxt', '.turbo')

SPEC = Spec(
    line_comments=('//',),
    block_comments=(('/*', '*/', False),),
    name_start='_$',
    name_part='_$',
    operators=('>>>=', '<<=', '>>=', '**=', '&&=', '||=', '??=', '...', '===', '!==', '>>>',
               '==', '!=', '<=', '>=', '&&', '||', '??', '?.', '=>', '++', '--',
               '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<', '>>', '**'),
    regex=True, template=True, shebang=True,
    keyword_expr=frozenset({'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete', 'void',
                            'throw', 'case', 'do', 'else', 'yield', 'await'}),
    regex_after_paren=frozenset({'if', 'while', 'for', 'with'}),
)

DECL = frozenset({'const', 'let', 'var'})
ASSIGN = frozenset({'=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '>>>=', '&=', '|=', '^=',
                    '&&=', '||=', '??='})
INCDEC = frozenset({'++', '--'})
CONTROL = frozenset({'if', 'for', 'while', 'switch', 'catch', 'with'})
RESERVED = frozenset({'function', 'class', 'new', 'return', 'typeof', 'void', 'delete', 'in', 'of',
                      'instanceof', 'case', 'do', 'else', 'yield', 'await', 'throw', 'import', 'export',
                      'default', 'extends', 'try', 'finally', 'static', 'const', 'let', 'var'})
MODIFIERS = frozenset({'static', 'async', 'get', 'set', 'public', 'private', 'protected', 'readonly',
                       'override', 'abstract', 'declare', 'accessor'})
NONEND = frozenset({'else', 'do', 'typeof', 'new', 'delete', 'void', 'in', 'of', 'instanceof', 'case',
                    'yield', 'await', 'throw', 'const', 'let', 'var', 'function', 'class', 'if', 'while',
                    'for', 'switch', 'try', 'finally', 'catch', 'with', 'import', 'export', 'default',
                    'extends', 'static'})
DECL_LIKE = frozenset({'function', 'class', 'const', 'let', 'var'})
CONTROL_PAREN = frozenset({'if', 'while', 'for', 'with'})
PURE_METHODS = frozenset({'toLowerCase', 'toUpperCase', 'trim', 'trimStart', 'trimEnd', 'normalize'})
PURE_FUNCS = frozenset({'encodeURIComponent', 'encodeURI', 'decodeURIComponent', 'decodeURI',
                        'Number', 'String', 'Boolean', 'parseInt', 'parseFloat', 'isNaN', 'isFinite'})
MATH_FUNCS = frozenset({'abs', 'ceil', 'floor', 'round', 'trunc', 'sign', 'sqrt', 'cbrt', 'exp', 'log',
                        'log2', 'log10', 'log1p', 'sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'atan2',
                        'sinh', 'cosh', 'tanh', 'min', 'max', 'pow', 'hypot'})
INTL = frozenset({'NumberFormat', 'DateTimeFormat', 'Collator', 'PluralRules', 'ListFormat',
                  'RelativeTimeFormat', 'Segmenter', 'DurationFormat', 'DisplayNames', 'Locale'})
ITER = frozenset({'forEach', 'map', 'filter', 'reduce', 'reduceRight', 'some', 'every', 'find',
                  'findIndex', 'flatMap', 'sort', 'toSorted'})
ARRAY_PRODUCERS = frozenset({('Array', 'from'), ('Array', 'of'), ('Object', 'keys'),
                             ('Object', 'values'), ('Object', 'entries')})
ARRAY_METHODS = frozenset({'map', 'filter', 'slice', 'concat', 'flat', 'flatMap', 'sort', 'toSorted',
                           'toReversed', 'toSpliced', 'reverse', 'splice', 'fill', 'split', 'match'})
LITERAL_NAMES = frozenset({'true', 'false', 'null', 'undefined'})

FAMILIES = ('regex', 'construct', 'invariant')
REASON_REGEX = ('Construct the same regular expression once. A stateless RegExp with literal arguments '
                'can move to module scope; check flags, shared lastIndex and cold start before applying.')
REASON_CONSTRUCT = ('Construct the same Intl formatter once. Literal arguments make the instance '
                    'shareable; check that no caller relies on a fresh object.')
REASON_INVARIANT = ('Candidate invariant. Check empty iterables, null or undefined values, exceptions, '
                    'type, mutation and side effects before hoisting.')


def _expression_end(tk, a):
    depth = 0
    for i in range(a, len(tk.sig)):
        t = tk.sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            if depth == 0:
                return i
            depth -= 1
        elif depth == 0 and t.text in (',', ';'):
            return i
    return len(tk.sig)


def _skip_init(tk, j):
    depth = 0
    while j < len(tk.sig):
        t = tk.sig[j]
        if t.kind == 'punct':
            if t.text in OPEN:
                depth += 1
            elif t.text in CLOSE:
                if depth == 0:
                    return j
                depth -= 1
            elif depth == 0 and t.text in (',', ';'):
                return j
        j += 1
    return j


def _chain_before(tk, k):
    """(root, end) when tokens ending at k form name(.name)*, else None."""
    sig = tk.sig
    if not (0 <= k < len(sig)) or sig[k].kind != 'name':
        return None
    j = k
    while j >= 2 and _is(tk, j - 1, '.') and sig[j - 2].kind == 'name':
        j -= 2
    if j >= 1 and _is(tk, j - 1, '.', '?.'):
        return None
    if j >= 1 and sig[j - 1].kind == 'name' and sig[j - 1].text in DECL_LIKE:
        return None
    return (j, k)


def _path(tk, chain):
    root, end = chain
    return '.'.join(tk.sig[i].text for i in range(root, end + 1) if tk.sig[i].kind == 'name')


def _collect_writes(tk, a, b, decl_eq):
    """Names and member paths assigned inside [a, b). Declarator initializers do not count."""
    sig = tk.sig
    names = set()
    paths = set()

    def root_of(k):
        if k > 0 and _is(tk, k - 1, '.', '?.'):
            chain = _chain_before(tk, k)
            if chain is not None:
                paths.add(_path(tk, chain))
        else:
            names.add(sig[k].text)

    for i in range(a, b):
        t = sig[i]
        if t.kind == 'punct':
            if t.text in ASSIGN and i not in decl_eq:
                p = i - 1
                if p >= a and sig[p].kind == 'name':
                    root_of(p)
                elif p >= a and _is(tk, p, ']', '}'):
                    op = tk.open_of.get(p)
                    if op is not None:
                        for k in range(op + 1, p):
                            if sig[k].kind == 'name':
                                names.add(sig[k].text)
            elif t.text in INCDEC:
                for q in (i - 1, i + 1):
                    if a <= q < b and sig[q].kind == 'name':
                        root_of(q)
        elif t.kind == 'name':
            if t.text == 'for' and _is(tk, i + 1, '('):
                close = tk.closer(i + 1)
                if close < b and sig[i + 2].kind == 'name' and sig[i + 2].text not in DECL:
                    for k in range(i + 2, close):
                        if sig[k].kind == 'name':
                            if sig[k].text in ('of', 'in'):
                                break
                            names.add(sig[k].text)
                        elif not _is(tk, k, ','):
                            break
            elif t.text == 'delete':
                chain = _chain_before(tk, i + 1)
                if chain is not None:
                    paths.add(_path(tk, chain))
    return names, paths


def _body_brace(tk, j):
    """Index of the brace that opens a function body after its parameters, or None."""
    sig = tk.sig
    if j >= len(sig):
        return None
    if _is(tk, j, '{'):
        return j
    if not _is(tk, j, ':'):
        return None
    depth = 0
    ang = 0
    for i in range(j + 1, len(sig)):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x == '{' and depth == 0:
            if ang:
                depth += 1
                continue
            c = tk.closer(i)
            return c + 1 if _is(tk, c + 1, '{') else i
        if x in OPEN:
            depth += 1
        elif x in CLOSE:
            if depth == 0:
                return None
            depth -= 1
        elif depth == 0:
            if x == '=>':
                return None
            if x == '<':
                ang += 1
            elif x == '>' and ang:
                ang -= 1
            elif x in (';', '='):
                return None
    return None


def _arrow_after_type(tk, j):
    """Index of the arrow after a TypeScript return type that follows the ')' at j."""
    sig = tk.sig
    depth = 0
    ang = 0
    last = None
    for i in range(j + 2, min(len(sig), j + 402)):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x in OPEN:
            if x == '{' and depth == 0:
                if last is not None and last == i - 1:
                    return last
                i = tk.closer(i)
                continue
            depth += 1
        elif x in CLOSE:
            if depth == 0:
                return last
            depth -= 1
        elif depth == 0:
            if x == '=>':
                if ang == 0:
                    last = i
            elif x == '<':
                ang += 1
            elif x == '>' and ang:
                ang -= 1
            elif x in (';', ',', '='):
                return last
    return last


def _skip_generics(tk, j):
    sig = tk.sig
    depth = 0
    for i in range(j, min(len(sig), j + 2002)):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x == '<':
            depth += 1
        elif x in ('>', '>>', '>>>'):
            depth -= len(x)
            if depth <= 0:
                return i + 1
        elif depth and x in (';', '{', '}', ')', ']'):
            return None
    return None


def _plain(text):
    if len(text) >= 2 and text[0] in '"\'' and text[-1] == text[0] and '\\' not in text:
        return text[1:-1]
    return None


def _literal_only(tk, a, b):
    """True when every token in [a, b) is a literal or an object key, so the value is constant."""
    sig = tk.sig
    for i in range(a, b):
        t = sig[i]
        if t.kind in ('string', 'number'):
            continue
        if t.kind == 'punct' and t.text in ('{', '}', '[', ']', ':', ','):
            continue
        if t.kind == 'name':
            key = _is(tk, i + 1, ':') and (i == a or _is(tk, i - 1, '{', ','))
            if key or t.text in LITERAL_NAMES:
                continue
        return False
    return True


def _starts_statement(tk, i):
    """True when token i can begin a statement: after a boundary or a line break that ends one."""
    if i <= 0:
        return True
    sig = tk.sig
    p = sig[i - 1]
    if p.kind == 'punct':
        if p.text in (';', '{', '}'):
            return True
        if p.text == ':':
            return i >= 2 and sig[i - 2].kind == 'name'
        if p.text == ')':
            op = tk.open_of.get(i - 1)
            if not op or sig[op - 1].kind != 'name' or sig[op - 1].text in CONTROL_PAREN:
                return False
        elif p.text not in ('++', '--', ']'):
            return False
    elif p.kind == 'name':
        if p.text in NONEND:
            return False
    elif p.kind not in ('number', 'string', 'regex'):
        return False
    return '\n' in tk.src[p.end:sig[i].start]


class _File:
    def __init__(self, tk, ts):
        self.tk = tk
        self.ts = ts
        self.functions = []
        self.loops = []
        self.decls = {}
        self.inits = {}
        self.annots = {}
        self.bound = set()
        self.decl_eq = set()
        self._scan()
        self.functions.sort(key=lambda f: f['start'])
        self.owner = owners(tk, self.functions)
        self.loop_owner = owners(tk, self.loops)
        self.written, self.paths = _collect_writes(tk, 0, len(tk.sig), self.decl_eq)

    def _decl(self, name, idx, kind, kw, has_init=True):
        self.decls.setdefault(name, []).append((idx, kind, kw, has_init))
        self.bound.add(name)

    def _scan(self):
        tk = self.tk
        sig = tk.sig
        for i in range(len(sig)):
            t = sig[i]
            if t.kind == 'punct':
                if t.text == '=>':
                    self._arrow_single(i)
                elif t.text == ')':
                    self._arrow_paren(i)
            elif t.kind == 'name':
                x = t.text
                if x == 'function':
                    self._function(i)
                elif x in DECL:
                    self._declarators(i)
                elif x in ('for', 'while'):
                    self._loop(i)
                elif x == 'do':
                    self._do(i)
                elif x == 'import':
                    self._import(i)
                elif x == 'catch':
                    if _is(tk, i + 1, '(') and _name(tk, i + 2):
                        self.bound.add(_name(tk, i + 2))
                elif x == 'class':
                    if _name(tk, i + 1):
                        self.bound.add(_name(tk, i + 1))
                elif x not in RESERVED and x not in MODIFIERS:
                    self._method(i)

    def _binding(self, start):
        tk = self.tk
        k = start - 1
        if k >= 1 and _is(tk, k, '=', ':') and tk.sig[k - 1].kind == 'name':
            return tk.sig[k - 1].text
        return None

    def _params(self, a, b):
        tk = self.tk
        sig = tk.sig
        out = []
        if b <= a:
            return out
        items = _split_args(tk, a, b)
        if items is None:
            return out
        for s, e in items:
            names = []
            depth = 0
            for i in range(s, e):
                t = sig[i]
                if t.kind == 'punct':
                    if t.text in OPEN:
                        depth += 1
                    elif t.text in CLOSE:
                        depth -= 1
                    elif depth == 0 and t.text in ('=', ':', '?'):
                        if t.text == ':' and names and e > i + 1:
                            self.annots[names[-1][0]] = tk.src[sig[i + 1].start:sig[e - 1].end]
                        break
                elif t.kind == 'name' and t.text not in MODIFIERS and t.text != 'this':
                    if depth > 0 or not names:
                        names.append((t.text, i))
            for name, idx in names:
                self._decl(name, idx, 'param', idx)
            out.extend(names)
        return out

    def _arrow(self, start, arrow):
        tk = self.tk
        sig = tk.sig
        is_async = start > 0 and _name(tk, start - 1) == 'async'
        if sig[start].kind == 'name':
            params = self._params(start, start + 1)
        else:
            params = self._params(start + 1, tk.closer(start))
        if _is(tk, arrow + 1, '{'):
            body = (arrow + 2, tk.closer(arrow + 1))
        else:
            body = (arrow + 1, _expression_end(tk, arrow + 1))
        self.functions.append(dict(name=self._binding(start) or 'anonymous', start=start, body=body,
                                   params=params, is_async=is_async))

    def _arrow_single(self, i):
        tk = self.tk
        p = i - 1
        if p >= 0 and tk.sig[p].kind == 'name' and not _is(tk, p - 1, ':', '.', '?.'):
            self._arrow(p, i)

    def _arrow_paren(self, j):
        tk = self.tk
        if _is(tk, j + 1, '=>'):
            self._arrow(tk.opener(j), j + 1)
        elif self.ts and _is(tk, j + 1, ':'):
            k = _arrow_after_type(tk, j)
            if k is not None:
                self._arrow(tk.opener(j), k)

    def _function(self, i):
        tk = self.tk
        j = i + 1
        if _is(tk, j, '*'):
            j += 1
        name = _name(tk, j)
        if name:
            self.bound.add(name)
            j += 1
        if not _is(tk, j, '('):
            return
        close = tk.closer(j)
        o = _body_brace(tk, close + 1)
        if o is None:
            return
        self.functions.append(dict(name=name or self._binding(i) or 'anonymous', start=i,
                                   body=(o + 1, tk.closer(o)), params=self._params(j + 1, close),
                                   is_async=i > 0 and _name(tk, i - 1) == 'async'))

    def _method(self, i):
        tk = self.tk
        sig = tk.sig
        name = sig[i].text
        j = i + 1
        if _is(tk, j, '<'):
            j = _skip_generics(tk, j)
            if j is None:
                return
        if not _is(tk, j, '('):
            return
        close = tk.closer(j)
        o = _body_brace(tk, close + 1)
        if o is None:
            return
        k = i - 1
        is_async = False
        while k >= 0 and ((sig[k].kind == 'name' and sig[k].text in MODIFIERS) or _is(tk, k, '*')):
            if sig[k].kind == 'name' and sig[k].text == 'async':
                is_async = True
            k -= 1
        if k < 0 or not _is(tk, k, '{', '}', ';', ','):
            return
        self.functions.append(dict(name=name, start=i, body=(o + 1, tk.closer(o)),
                                   params=self._params(j + 1, close), is_async=is_async))

    def _declarators(self, i):
        tk = self.tk
        sig = tk.sig
        n = len(sig)
        kw = sig[i].text
        j = i + 1
        while j < n:
            name_idx = None
            if _is(tk, j, '{', '['):
                close = tk.closer(j)
                for k in range(j + 1, close):
                    if sig[k].kind == 'name':
                        self._decl(sig[k].text, k, 'pattern', i)
                j = close + 1
            elif sig[j].kind == 'name':
                name_idx = j
                self._decl(sig[j].text, j, kw, i, False)
                j += 1
            else:
                return
            if _is(tk, j, ':'):
                e = j + 1
                while e < n and not _is(tk, e, '=', ',', ';') and sig[e].text not in CLOSE:
                    e += 1
                if name_idx is not None and e > j + 1:
                    self.annots[sig[name_idx].text] = tk.src[sig[j + 1].start:sig[e - 1].end]
                j = e
            if _is(tk, j, '='):
                self.decl_eq.add(j)
                e = _skip_init(tk, j + 1)
                if name_idx is not None:
                    self.inits[sig[name_idx].text] = (j + 1, e)
                    self.decls[sig[name_idx].text][-1] = (name_idx, kw, i, True)
                j = e
            if _is(tk, j, ','):
                j += 1
                continue
            return

    def _loop(self, i):
        tk = self.tk
        j = i + 1
        if tk.sig[i].text == 'for' and _name(tk, j) == 'await':
            j += 1
        if not _is(tk, j, '('):
            return
        close = tk.closer(j)
        if not _is(tk, close + 1, '{'):
            return
        o = close + 1
        c = tk.closer(o)
        self.loops.append(dict(start=i, body=(o + 1, c), end=c))

    def _do(self, i):
        if _is(self.tk, i + 1, '{'):
            o = i + 1
            c = self.tk.closer(o)
            self.loops.append(dict(start=i, body=(o + 1, c), end=c))

    def _import(self, i):
        tk = self.tk
        sig = tk.sig
        j = i + 1
        while j < len(sig) and not _is(tk, j, ';', '(', '=') and sig[j].kind != 'string':
            if sig[j].kind == 'name' and sig[j].text not in ('from', 'as'):
                self.bound.add(sig[j].text)
            j += 1


def _hoist(tk, f, calls, family, prefix, reason):
    """Build one site that moves each call in calls to module scope."""
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    at = insert_offset(tk, toplevel_statement_start(tk, f['start']), shebang=True)

    def build(subset):
        edits = [(sig[a].start, sig[b].end, alias) for a, b, alias, _ in subset]
        edits.append((at, at, ''.join(line + eol for _, _, _, line in subset)))
        return rewrite(src, SPEC, edits)

    variants = {}
    whole = build(calls)
    if whole is not None:
        variants[prefix + '_all'] = whole
    if 1 < len(calls) <= 4:
        for call in calls:
            one = build([call])
            if one is not None:
                variants['%s_%d_%d' % (prefix, sig[call[0]].line, tk.col(call[0]))] = one
    if not variants:
        return None
    return Site(f['name'], sig[calls[0][0]].line, family, reason, variants)


def _regex_sites(tk, info):
    if 'RegExp' in info.bound or 'RegExp' in info.written:
        return []
    sig = tk.sig
    out = []
    for f in info.functions:
        a, b = f['body']
        calls = []
        i = a
        while i < b:
            if (info.owner[i] is f and _name(tk, i) == 'new' and _name(tk, i + 1) == 'RegExp'
                    and _is(tk, i + 2, '(')):
                close = tk.closer(i + 2)
                args = _split_args(tk, i + 3, close)
                ok = (args is not None and 1 <= len(args) <= 2
                      and all(e - s == 1 and sig[s].kind == 'string' for s, e in args))
                if ok and len(args) == 2:
                    flags = _plain(sig[args[1][0]].text)
                    ok = flags is not None and 'g' not in flags and 'y' not in flags
                if ok:
                    alias = '_ghost_rx_%d_%d' % (sig[i].line, tk.col(i))
                    if alias not in tk.src:
                        line = 'const %s = new RegExp%s;' % (alias, tk.src[sig[i + 2].start:sig[close].end])
                        calls.append((i, close, alias, line))
                i = close + 1
                continue
            i += 1
        if calls and len(calls) <= 10:
            site = _hoist(tk, f, calls, 'regex', 'pattern', REASON_REGEX)
            if site is not None:
                out.append(site)
    return out


def _construct_sites(tk, info):
    if 'Intl' in info.bound or 'Intl' in info.written:
        return []
    sig = tk.sig
    out = []
    for f in info.functions:
        a, b = f['body']
        calls = []
        i = a
        while i < b:
            if (info.owner[i] is f and _name(tk, i) == 'new' and _name(tk, i + 1) == 'Intl'
                    and _is(tk, i + 2, '.') and _name(tk, i + 3) in INTL and _is(tk, i + 4, '(')):
                close = tk.closer(i + 4)
                if _literal_only(tk, i + 5, close):
                    alias = '_ghost_intl_%d_%d' % (sig[i].line, tk.col(i))
                    if alias not in tk.src:
                        line = 'const %s = new Intl.%s%s;' % (alias, sig[i + 3].text,
                                                             tk.src[sig[i + 4].start:sig[close].end])
                        calls.append((i, close, alias, line))
                i = close + 1
                continue
            i += 1
        if calls and len(calls) <= 10:
            site = _hoist(tk, f, calls, 'construct', 'construct', REASON_CONSTRUCT)
            if site is not None:
                out.append(site)
    return out


def _annotation_is_array(text):
    return '[]' in text or 'Array<' in text or 'ReadonlyArray<' in text


def _array_like(tk, info, k, seen=()):
    """True when the expression ending at token k is known to be an array."""
    sig = tk.sig
    if _is(tk, k, ']'):
        op = tk.open_of.get(k)
        if op is None or not _is(tk, op, '['):
            return False
        return not (op > 0 and (sig[op - 1].kind == 'name' or _is(tk, op - 1, ')', ']')))
    if _is(tk, k, ')'):
        op = tk.open_of.get(k)
        if not op or sig[op - 1].kind != 'name':
            return False
        if _is(tk, op - 2, '.') and sig[op - 3].kind == 'name':
            method = sig[op - 1].text
            if (sig[op - 3].text, method) in ARRAY_PRODUCERS:
                return True
            if method in ARRAY_METHODS:
                return method in ('split', 'match') or _array_like(tk, info, op - 4, seen)
        return False
    chain = _chain_before(tk, k)
    if chain is None or chain[0] != chain[1]:
        return False
    name = sig[chain[0]].text
    if name in seen:
        return False
    entries = info.decls.get(name)
    if not entries or len(entries) != 1:
        return False
    idx, kind, _, has_init = entries[0]
    if kind == 'param':
        return _annotation_is_array(info.annots.get(name, ''))
    if kind not in DECL or not has_init or name not in info.inits:
        return False
    s, e = info.inits[name]
    if s >= e:
        return False
    return _init_is_array(tk, info, s, seen + (name,))


def _init_is_array(tk, info, s, seen):
    sig = tk.sig
    if _is(tk, s, '['):
        return True
    if _name(tk, s) == 'new' and _name(tk, s + 1) == 'Array' and _is(tk, s + 2, '('):
        return True
    if sig[s].kind == 'name' and _is(tk, s + 1, '.') and sig[s + 2].kind == 'name' and _is(tk, s + 3, '('):
        method = sig[s + 2].text
        if (sig[s].text, method) in ARRAY_PRODUCERS:
            return True
        if method in ARRAY_METHODS:
            return method in ('split', 'match') or _array_like(tk, info, s - 1, seen)
    return False


def _iterations(tk, info):
    """Synchronous array callbacks that run once per element."""
    sig = tk.sig
    out = []
    for i in range(len(sig)):
        if not (sig[i].kind == 'name' and sig[i].text in ITER and _is(tk, i - 1, '.') and _is(tk, i + 1, '(')):
            continue
        args = _split_args(tk, i + 2, tk.closer(i + 1))
        if not args:
            continue
        s, e = args[0]
        cb = next((f for f in info.functions if s <= f['start'] < e), None)
        if cb is None or cb['is_async'] or not _array_like(tk, info, i - 2):
            continue
        stmt = statement_start(tk, i, info.ts)
        if not tk.at_line_start(sig[stmt].start) or not _starts_statement(tk, stmt):
            continue
        out.append(dict(cb=cb, stmt=stmt, end=statement_end(tk, stmt), call=i))
    return out


def _units(tk, info):
    sig = tk.sig
    units = []
    for lp in info.loops:
        i = lp['start']
        start = i
        prev = i - 1
        if prev >= 0 and _is(tk, prev, ':'):
            if prev >= 1 and sig[prev - 1].kind == 'name' and tk.at_line_start(sig[prev - 1].start):
                start = prev - 1
            else:
                continue
        elif not _starts_statement(tk, i):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        units.append(dict(fn=info.owner[i], loop=lp, body=lp['body'], stable=(i, lp['end'] + 1),
                          insert=start))
    for it in _iterations(tk, info):
        units.append(dict(fn=it['cb'], loop=None, body=it['cb']['body'], stable=(it['stmt'], it['end']),
                          insert=it['stmt'], name_fn=info.owner[it['call']]))
    return units


def _stable_names(info, start):
    names = set()
    for name, entries in info.decls.items():
        if len(entries) != 1 or name in info.written:
            continue
        idx, kind, kw, has_init = entries[0]
        if idx >= start or kind not in ('const', 'let', 'var', 'param') or not has_init:
            continue
        if kw is not None and kind != 'param' and info.owner[kw] is None and info.tk.col(kw) == 1 \
                and kind != 'const':
            continue
        names.add(name)
    return names


def _method_call(tk, i, stable, names):
    sig = tk.sig
    if (_name(tk, i) not in PURE_METHODS or not _is(tk, i + 1, '(') or not _is(tk, i + 2, ')')
            or not _is(tk, i - 1, '.')):
        return None
    k = i - 2
    if k < 0 or sig[k].kind != 'name' or (k >= 1 and _is(tk, k - 1, '.', '?.')):
        return None
    if k >= 1 and sig[k - 1].kind == 'name' and sig[k - 1].text in DECL_LIKE:
        return None
    if sig[k].text not in stable or sig[k].text in names:
        return None
    return (k, i + 2)


def _pure_call(tk, info, i, stable, names):
    callee = _name(tk, i)
    if callee == 'Math':
        if not (_is(tk, i + 1, '.') and _name(tk, i + 2) in MATH_FUNCS and _is(tk, i + 3, '(')):
            return None
        opener = i + 3
    elif callee in PURE_FUNCS and _is(tk, i + 1, '('):
        opener = i + 1
    else:
        return None
    if callee in info.bound or callee in info.written or callee in names:
        return None
    close = tk.closer(opener)
    args = _split_args(tk, opener + 1, close)
    if args is None:
        return None
    for s, e in args:
        if e - s != 1:
            return None
        t = tk.sig[s]
        if t.kind in ('string', 'number'):
            continue
        if t.kind != 'name' or t.text not in stable or t.text in names:
            return None
    return (i, close)


def _first_call(tk, info, unit):
    a, b = unit['body']
    names, _ = _collect_writes(tk, unit['stable'][0], unit['stable'][1], info.decl_eq)
    stable = _stable_names(info, unit['insert'])
    for i in range(a, b):
        if info.owner[i] is not unit['fn'] or info.loop_owner[i] is not unit['loop']:
            continue
        if tk.sig[i].kind != 'name':
            continue
        found = _method_call(tk, i, stable, names) or _pure_call(tk, info, i, stable, names)
        if found is not None:
            return found
    return None


def _invariant_sites(tk, info):
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for unit in _units(tk, info):
        call = _first_call(tk, info, unit)
        if call is None:
            continue
        line = sig[unit['insert']].line
        alias = '_ghost_invariant_%d' % line
        if alias in src:
            continue
        a, b = call
        at = tk.line_start(sig[unit['insert']].start)
        edits = [(sig[a].start, sig[b].end, alias),
                 (at, at, '%sconst %s = %s;%s' % (tk.indent(unit['insert']), alias,
                                                  src[sig[a].start:sig[b].end], eol))]
        new = rewrite(src, SPEC, edits)
        if new is not None:
            fn = unit.get('name_fn', unit['fn'])
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant', REASON_INVARIANT,
                            {'invariant_%d' % line: new}))
    return out


def discover(src, path=''):
    ts = path.lower().endswith(('.ts', '.mts', '.cts', '.tsx'))
    tk = Tokens(src, Lexer(SPEC).lex(src))
    info = _File(tk, ts)
    sites = _regex_sites(tk, info) + _construct_sites(tk, info) + _invariant_sites(tk, info)
    return sorted(sites, key=lambda s: s.line)
