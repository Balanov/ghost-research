"""Perl: compile a literal qr// once at file scope, hoist a pure loop invariant.

Covered:
- `qr/.../` with no interpolation and no modifiers, written inside a sub at
  file scope (named or anonymous): the compiled pattern becomes a file-scope
  `my` declared after the leading package/use/require/no statements, and the
  whole qr expression is replaced by that variable. A scalar holding a compiled
  Regexp works in a match, in split and as an argument.
- a one-argument pure builtin call (length, lc, uc, int, abs, sqrt, log, exp) on
  a stable lexical name inside a while/until/for/foreach loop: the call is
  hoisted into a `my` right before the loop.

A plain `/.../` regex literal is compiled once when the file is parsed, so it
is not a finding.

Lexer limits: heredocs (<<) and format declarations end the scan of the file as
unsupported. POD blocks (a line beginning with =word through =cut) and the
__END__/__DATA__ section are read as comments. q(), qq(), qw(), qx(), qr//,
m//, s///, tr/// and y/// are read with any non-word delimiter; bracketing
delimiters nest.
"""
from __future__ import annotations

import re
from dataclasses import replace

from .. import c_like
from ..c_like import Lang, Pure, make
from ..core import (CLOSE, OPEN, LexError, Site, Spec, eol_of, insert_offset,
                    is_punct as _is, name_at as _name, rewrite)

KEYWORDS = frozenset('''BEGIN CHECK END INIT UNITCHECK and cmp continue do else elsif eq
for foreach ge goto gt if last le local lt my ne next no not or our package redo require
return state sub unless until use while xor'''.split())

# Builtins that take a parenthesised argument list without mutating it. They are
# excluded from the engine's call-argument risk scan; mutating builtins are
# handled separately and names the file defines itself are calls again.
_BUILTINS = '''abs atan2 binmode bless caller chdir chmod chown chr chroot close closedir cos
defined delete die each endgrent endhostent endnetent endprotoent endpwent endservent eof eval
exec exists exit exp fcntl fileno flock floor fork getc getgrent getgrgid getgrnam gethostbyaddr
gethostbyname gethostent getlogin getnetbyaddr getnetbyname getnetent getpeername getpgrp
getppid getpriority getprotobyname getprotobynumber getprotoent getpwent getpwnam getpwuid
getservbyname getservbyport getservent getsockname getsockopt glob gmtime hex index int ioctl
join keys kill lc lcfirst length link listen localtime log lstat map mkdir msgctl msgget msgrcv
msgsnd oct open opendir ord pack pipe pop pos print printf push quotemeta rand read readdir
readline readlink readpipe recv ref rename reset reverse rewinddir rindex rmdir say scalar
seek seekdir select semctl semget semop send setgrent setpgrp setpriority setprotoent setpwent
setservent setsockopt shift shmctl shmget shmread shmwrite shutdown sin sleep socket socketpair
sort splice split sprintf sqrt srand stat study substr symlink syscall sysopen sysread sysseek
system syswrite tell telldir tied tie time times truncate uc ucfirst umask undef unlink unpack
unshift untie utime values vec wait waitpid wantarray warn write'''.split()
CONTROL = frozenset(_BUILTINS) | KEYWORDS

PERL_OPERATORS = ('<=>', '**=', '//=', '&&=', '||=', '<<=', '>>=', '...', '=~', '!~', '==',
                  '!=', '<=', '>=', '=>', '->', '::', '++', '--', '+=', '-=', '*=', '/=', '.=',
                  '%=', '&=', '|=', '^=', '<<', '>>', '**', '//', '&&', '||', '..', '~~')
ASSIGN_OPS = frozenset({'=', '+=', '-=', '*=', '/=', '.=', '%=', '**=', '&=', '|=', '^=', '<<=',
                        '>>=', '&&=', '||=', '//=', 'x='})

KEYWORD_EXPR = frozenset('''split grep map join return print printf say die warn push unshift
and or not xor if unless while until elsif when given sort reverse scalar defined ref eval do
lc uc length int abs sqrt log exp'''.split())
REGEX_AFTER_PAREN = frozenset({'if', 'elsif', 'unless', 'while', 'until'})

_CUT = re.compile(r'(?m)^=cut(?![A-Za-z0-9_])')
_FORMAT_AT = re.compile(r'format[ \t]+(?:[A-Za-z_]\w*[ \t]*)?=(?![=>])')
_OPEN_CLOSE = {'(': ')', '[': ']', '{': '}', '<': '>'}
_BAD_DELIMS = ')}]>;:,\\'
_PREV_BLOCK = frozenset({'sub', 'package', 'use', 'require', 'no', '&', '->', '::'})
MUTATORS = frozenset({'push', 'unshift', 'pop', 'shift', 'splice', 'chomp', 'chop', 'delete',
                      'undef', 'tie', 'given'})


def _prev_context(src, i):
    """Word or operator immediately before i, skipping whitespace."""
    j = i - 1
    while j >= 0 and src[j] in ' \t\r\n':
        j -= 1
    if j < 0:
        return ''
    if src[j].isalnum() or src[j] == '_':
        k = j
        while k >= 0 and (src[k].isalnum() or src[k] == '_'):
            k -= 1
        return src[k + 1:j + 1]
    if src[j] == '>' and j >= 1 and src[j - 1] == '-':
        return '->'
    if src[j] == ':' and j >= 1 and src[j - 1] == ':':
        return '::'
    return src[j]


def _regex_interpolates(pat):
    """True when a regex pattern would interpolate a variable (or is not provably literal)."""
    j, n = 0, len(pat)
    while j < n:
        c = pat[j]
        if c == '\\':
            j += 2
            continue
        if c == '@':
            return True
        if c == '$':
            if j + 1 >= n or pat[j + 1] in ')|':
                j += 1
                continue
            return True
        j += 1
    return False


def _interpolates_string(text):
    """Conservative: any unescaped $ or @ in a double-quoted or qq string interpolates."""
    j, n = 0, len(text)
    while j < n:
        c = text[j]
        if c == '\\':
            j += 2
            continue
        if c in '$@':
            return True
        j += 1
    return False


def _read_tail(src, start, delim, op, tok_start):
    """Read text from start through the next unescaped delim. Returns (end, cstart, cend, delim)."""
    j, n = start, len(src)
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == delim:
            return j + 1, start, j, delim
        j += 1
    raise LexError('unterminated %s at line %d' % (op, src.count('\n', 0, tok_start) + 1))


def _read_part(src, k, delim, op, tok_start):
    """Read one delimited part whose opening delimiter is at k."""
    close = _OPEN_CLOSE.get(delim)
    if close is None:
        return _read_tail(src, k + 1, delim, op, tok_start)
    j, n = k + 1, len(src)
    depth = 1
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == delim:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return j + 1, k + 1, j, close
        j += 1
    raise LexError('unterminated %s at line %d' % (op, src.count('\n', 0, tok_start) + 1))


def _quote_op(src, i):
    """Specials hook: q qq qw qx qr m s tr y with any non-word delimiter."""
    c = src[i]
    if c == 'q':
        for op in ('qw', 'qq', 'qx', 'qr', 'q'):
            if src.startswith(op, i):
                break
    elif c in 'msy':
        op = c
    elif c == 't':
        if not src.startswith('tr', i):
            return None
        op = 'tr'
    else:
        return None
    if _prev_context(src, i) in _PREV_BLOCK:
        return None
    n = len(src)
    k = i + len(op)
    while k < n and src[k] in ' \t\r\n':
        k += 1
    if k >= n:
        return None
    d = src[k]
    if d.isalnum() or d == '_' or d in _BAD_DELIMS or src.startswith('=>', k):
        return None
    end, cstart, cend, close = _read_part(src, k, d, op, i)
    if op in ('s', 'tr', 'y'):
        if d in '([{<':
            k2 = end
            while k2 < n and src[k2] in ' \t\r\n':
                k2 += 1
            if k2 >= n:
                raise LexError('unterminated %s at line %d' % (op, src.count('\n', 0, i) + 1))
            d2 = src[k2]
            if d2.isalnum() or d2 == '_' or d2 in _BAD_DELIMS or src.startswith('=>', k2):
                raise LexError('unterminated %s at line %d' % (op, src.count('\n', 0, i) + 1))
            end, s2, e2, close2 = _read_part(src, k2, d2, op, i)
        else:
            end, s2, e2, close2 = _read_tail(src, end, d, op, i)
    base_end = end
    if op in ('m', 's', 'tr', 'y', 'qr'):
        j = end
        while j < n and src[j].isalpha():
            j += 1
        end = j
    if op == 'qr':
        pat = src[cstart:cend]
        if (end == base_end and not _regex_interpolates(pat)
                and '(?{' not in pat and '(??{' not in pat):
            return end, 'qr'
        return end, 'regex'
    if op in ('m', 's', 'tr', 'y'):
        return end, 'regex'
    if op == 'qw':
        return end, 'list'
    if op == 'qx':
        return end, 'interp'
    if op == 'q':
        return end, 'string'
    pat = src[cstart:cend]
    return end, ('interp' if _interpolates_string(pat) else 'string')


def _in_prototype(src, i):
    """True when position i sits between the parentheses of a sub prototype."""
    depth = 0
    j = i - 1
    while j >= 0:
        ch = src[j]
        if ch == ')':
            depth += 1
        elif ch == '(':
            if depth:
                depth -= 1
            else:
                k = j - 1
                while k >= 0 and src[k].isspace():
                    k -= 1
                e = k + 1
                while k >= 0 and (src[k].isalnum() or src[k] == '_'):
                    k -= 1
                if k + 1 == e:
                    return False
                while k >= 0 and src[k].isspace():
                    k -= 1
                s = k
                while k >= 0 and (src[k].isalnum() or src[k] == '_'):
                    k -= 1
                return src[k + 1:s + 1] == 'sub'
        elif depth == 0 and ch in ';{}':
            return False
        j -= 1
    return False

def _dollar(src, i):
    """Specials hook: read punctuation variables such as $/, $\", $', $], $^W and $#."""
    if i + 1 >= len(src):
        return None
    c = src[i + 1]
    if c == '#':
        return i + 2, 'name'
    if c in '_$@%' or c.isalnum():
        return None
    if c == '^':
        j = i + 2
        while j < len(src) and (src[j].isalnum() or src[j] == '_'):
            j += 1
        return j, 'name'
    if c in '()' and _in_prototype(src, i):
        return None
    if c in '!"$\'()*+,-./:;<=>?[\\]\x60|~&':
        return i + 2, 'name'
    return None

def _string(src, i):
    """Perl single- or double-quoted string, which may span lines; double quotes may interpolate."""
    q = src[i]
    j, n = i + 1, len(src)
    interp = False
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == q:
            return j + 1, ('interp' if (q == '"' and interp) else 'string')
        if q == '"' and c in '$@':
            interp = True
        j += 1
    raise LexError('unterminated string at line %d' % (src.count('\n', 0, i) + 1))


def _backtick(src, i):
    j, n = i + 1, len(src)
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '`':
            return j + 1, 'interp'
        j += 1
    raise LexError('unterminated backtick command at line %d' % (src.count('\n', 0, i) + 1))


def _pod_or_data(src, i):
    c = src[i]
    if c == '=':
        if i > 0 and src[i - 1] != '\n':
            return None
        if i + 1 >= len(src) or not (src[i + 1].isalpha() or src[i + 1] == '_'):
            return None
        m = _CUT.search(src, i)
        if m is None:
            return len(src), 'comment'
        end = src.find('\n', m.end())
        return (len(src) if end < 0 else end + 1), 'comment'
    if c == '_':
        if i > 0 and src[i - 1] != '\n':
            return None
        for word in ('__END__', '__DATA__'):
            if src.startswith(word, i):
                end = src.find('\n', i)
                line_end = len(src) if end < 0 else end
                if src[i:line_end].strip() == word:
                    return len(src), 'comment'
        return None
    return None


def _special(src, i):
    c = src[i]
    if c == '/':
        j = i - 1
        while j >= 0 and src[j] in ' \t\r\n':
            j -= 1
        if j >= 0 and (src[j] == '}' or (src[j] in '+-' and j >= 1 and src[j - 1] == src[j])):
            if src.startswith('//=', i):
                return i + 3, 'punct'
            if src.startswith('//', i):
                return i + 2, 'punct'
            if src.startswith('/=', i):
                return i + 2, 'punct'
            return i + 1, 'punct'
        return None
    if c == '$':
        return _dollar(src, i)
    if c == "'" or c == '"':
        return _string(src, i)
    if c == '`':
        return _backtick(src, i)
    if c == '=' or c == '_':
        return _pod_or_data(src, i)
    if c == 'x':
        if src.startswith('x=', i) and src[i + 2:i + 3] != '>':
            return i + 2, 'punct'
        return None
    if c in 'qmsyt':
        return _quote_op(src, i)
    return None


def _unsupported(src, i):
    if src.startswith('<<', i):
        return True
    if src[i] == 'f':
        ls = src.rfind('\n', 0, i) + 1
        if not src[ls:i].strip() and _FORMAT_AT.match(src, i):
            return True
    return False


SPEC = Spec(line_comments=('#',), char_literals=False, shebang=True, regex=True,
            name_start='_$@%', name_part='_$@%', operators=PERL_OPERATORS,
            keyword_expr=KEYWORD_EXPR, regex_after_paren=REGEX_AFTER_PAREN,
            specials=(_special,), unsupported=(_unsupported,))

PURE_FUNCTIONS = tuple((None, n, 1, 1) for n in
                       ('length', 'lc', 'uc', 'int', 'abs', 'sqrt', 'log', 'exp'))

_REASON_RX = ('Compile the pattern once when the file loads instead of on every evaluation: a '
              'qr// expression builds the same compiled regular expression each time it runs. An '
              'invalid pattern now fails at load time rather than at the first call, so check '
              'start-up cost and initialisation order.')
_REASON_INV = ('Move the same pure call on a name the file does not change before the loop. Check '
               'warnings and exceptions, locale-sensitive lc/uc, and whether a reference, tied '
               'variable or overloaded object aliases the value.')

CONFIG = Lang(
    code='perl', name='Perl', extensions=('.pl', '.pm', '.t'), spec=SPEC, keywords=KEYWORDS,
    skip_dirs=('blib', 'local', 'vendor', 'cover_db', '_build', '.build'),
    control=CONTROL,
    function_keywords=('sub',), keyword_no_parens=True,
    decl_keywords=('my', 'our', 'local', 'state'), param_style='sigil', sigil='$',
    implicit_locals=True,
    loop_keywords=('while', 'until', 'for'), foreach=('foreach',),
    loop_skip_decl=frozenset({'my', 'our', 'local', 'state'}), loop_parens=True,
    assign_ops=ASSIGN_OPS, incdec=frozenset({'++', '--'}),
    mutation_via_call=True, member_write_unstable=True,
    header_keywords=frozenset({'package', 'use', 'require', 'no'}),
    alias='$_ghost_{kind}_{line}_{col}',
    inv_decl='my ${alias} = {expr};',
    reason_invariant=_REASON_INV,
    pure=None,
    constructs=(),
)


# ---- file-scope regex constructs -------------------------------------------

def _header_anchor(tk):
    """Token index of the first statement after leading package/use/require/no statements."""
    sig = tk.sig
    n = len(sig)
    i = 0
    while i < n and sig[i].kind == 'name' and sig[i].text in CONFIG.header_keywords:
        j = i + 1
        depth = 0
        consumed = False
        while j < n:
            t = sig[j]
            if t.kind == 'punct':
                x = t.text
                if x in OPEN:
                    depth += 1
                elif x in CLOSE:
                    if depth == 0:
                        break
                    depth -= 1
                elif depth == 0 and x == ';':
                    j += 1
                    consumed = True
                    break
                elif depth == 0 and x == '{':
                    break
            j += 1
        if not consumed:
            break
        i = j
    return i


def _insert_at(tk, src, anchor):
    at = insert_offset(tk, anchor)
    if at == 0 and src.startswith('#!'):
        nl = src.find('\n')
        at = len(src) if nl < 0 else nl + 1
    return at


def _regex_pragmas_after(tk, anchor):
    """True when a lexical regex/string pragma appears after the header insertion point."""
    sig = tk.sig
    names = ('re', 'locale', 'feature', 'utf8', 'bytes')
    for i in range(anchor, len(sig) - 1):
        t = sig[i]
        if t.kind == 'name' and t.text in ('use', 'no'):
            nxt = sig[i + 1]
            if nxt.kind == 'name' and nxt.text in names:
                return True
            if t.text == 'use' and nxt.kind == 'number':
                return True
    return False


def _regex_sites(tk, info, cfg):
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    anchor = _header_anchor(tk)
    if anchor >= len(sig) or _regex_pragmas_after(tk, anchor):
        return []
    at = _insert_at(tk, src, anchor)
    out = []
    for f in info.functions:
        if info.owner[f['start']] is not None or f['start'] < anchor:
            continue
        a, b = f['body']
        calls = []
        for i in range(a, b):
            if sig[i].kind != 'qr' or info.owner[i] is not f:
                continue
            alias = cfg.alias.format(kind='rx', KIND='RX', line=sig[i].line, col=tk.col(i))
            if alias in src:
                continue
            calls.append((i, alias))
        if not calls or len(calls) > 10:
            continue
        lines = ['my %s = %s;' % (alias, src[sig[i].start:sig[i].end]) for i, alias in calls]
        insert = ''.join(line + eol + eol for line in lines)

        def build(subset):
            edits = [(sig[i].start, sig[i].end, alias) for i, alias in subset]
            edits.append((at, at, insert))
            return rewrite(src, cfg.spec, edits)

        variants = {}
        whole = build(calls)
        if whole is not None:
            variants['rx_all'] = whole
        if 1 < len(calls) <= 4:
            for i, alias in calls:
                one = build([(i, alias)])
                if one is not None:
                    variants['rx_%d_%d' % (sig[i].line, tk.col(i))] = one
        if variants:
            out.append(Site(f['name'], sig[calls[0][0]].line, 'regex', _REASON_RX, variants))
    return out


# ---- invariant support ------------------------------------------------------

def _decl_names(tk, i):
    sig = tk.sig
    n = len(sig)
    out = []
    j = i + 1
    if j < n and _is(tk, j, '('):
        close = tk.closer(j)
        for k in range(j + 1, close):
            if (sig[k].kind == 'name' and sig[k].text not in CONFIG.keywords
                    and (k == j + 1 or _is(tk, k - 1, ','))):
                out.append(sig[k].text)
        return out
    while j < n and sig[j].kind == 'name' and sig[j].text not in CONFIG.keywords:
        out.append(sig[j].text)
        j += 1
        if _is(tk, j, ','):
            j += 1
            continue
        break
    return out


def _pure_allowed(tk, info):
    names = {f[1] for f in PURE_FUNCTIONS}
    names -= info.function_names
    sig = tk.sig
    for i, t in enumerate(sig):
        if t.kind == 'name' and t.text == 'use' and _name(tk, i + 1) == 'subs':
            return ()
        if (t.kind == 'name' and t.text == 'CORE' and _is(tk, i + 1, '::')
                and _name(tk, i + 2) == 'GLOBAL'):
            return ()
        if (t.kind == 'punct' and t.text == '*' and i + 2 < len(sig)
                and sig[i + 1].kind == 'name' and sig[i + 1].text in names and _is(tk, i + 2, '=')):
            names.discard(sig[i + 1].text)
    return tuple(f for f in PURE_FUNCTIONS if f[1] in names)


def _unstable_names(tk, info):
    sig = tk.sig
    n = len(sig)
    bad = {'$_', '@_'}
    for i, t in enumerate(sig):
        if t.kind == 'name':
            if t.text == '$#' and i + 2 < n and sig[i + 1].kind == 'name' \
                    and sig[i + 2].kind == 'punct' and sig[i + 2].text in CONFIG.assign_ops:
                bad.add('@' + sig[i + 1].text)
            if t.text in ('our', 'local') and c_like._stmt_start(tk, i, CONFIG):
                bad.update(_decl_names(tk, i))
            elif t.text in MUTATORS:
                k = i + 1
                if _is(tk, k, '('):
                    k += 1
                if k < n and sig[k].kind == 'name':
                    bad.add(sig[k].text)
        elif t.kind == 'punct':
            if t.text == '\\' and i + 1 < n and sig[i + 1].kind == 'name':
                bad.add(sig[i + 1].text)
            elif t.text in CONFIG.assign_ops and i > 0 and _is(tk, i - 1, ')'):
                op = tk.opener(i - 1)
                decl = op >= 1 and sig[op - 1].kind == 'name' \
                    and sig[op - 1].text in ('my', 'our', 'local', 'state')
                if not decl:
                    for k in range(op + 1, i - 1):
                        if sig[k].kind == 'name' and sig[k].text not in CONFIG.keywords:
                            bad.add(sig[k].text)
            elif t.text in ('++', '--'):
                for q in (i - 1, i + 1):
                    if 0 <= q < n and _is(tk, q, ']', '}'):
                        root = c_like._chain_root(tk, CONFIG, q)
                        if root is not None:
                            bad.add(root)
            elif t.text in ('=~', '!~') and i + 1 < n and sig[i + 1].kind == 'regex':
                raw = sig[i + 1].text
                if raw[:1] in ('s', 'y') or raw.startswith('tr'):
                    target = i - 1
                    if target >= 0 and sig[target].kind == 'name':
                        bad.add(sig[target].text)
                    elif target >= 0 and _is(tk, target, ']', '}'):
                        root = c_like._chain_root(tk, CONFIG, target)
                        if root is not None:
                            bad.add(root)
    for lp in info.loops:
        s = lp['start']
        if sig[s].text not in ('for', 'foreach'):
            continue
        j = s + 1
        while j < n and sig[j].kind == 'name':
            if sig[j].text in ('my', 'our', 'local', 'state'):
                j += 1
                continue
            if sig[j].text in CONFIG.keywords or _is(tk, j, '('):
                break
            bad.add(sig[j].text)
            j += 1
    return bad


def _arg_write_functions(tk, info):
    sig = tk.sig
    bad = set()
    for f in info.functions:
        a, b = f['body']
        for i in range(a, b):
            if info.owner[i] is not f:
                continue
            if sig[i].kind == 'name' and sig[i].text == '$_' and _is(tk, i + 1, '['):
                close = tk.closer(i + 1)
                nxt = close + 1
                if nxt < len(sig) and sig[nxt].kind == 'punct' \
                        and (sig[nxt].text in CONFIG.assign_ops or sig[nxt].text in ('++', '--')):
                    bad.add(id(f))
                    break
                if i >= 1 and sig[i - 1].kind == 'punct' and sig[i - 1].text in ('++', '--'):
                    bad.add(id(f))
                    break
    return bad


def _risky_map(tk, info):
    sig = tk.sig
    n = len(sig)
    risk = {k: list(v) for k, v in info.risky.items()}
    safe = CONFIG.keywords | CONTROL | frozenset({'x', 'isa'})
    funcs = info.function_names
    for i, t in enumerate(sig):
        if t.kind != 'name':
            continue
        if i + 1 < n and _is(tk, i + 1, '('):
            if t.text in funcs:
                close = tk.closer(i + 1)
                for k in range(i + 2, close):
                    if sig[k].kind == 'name' and sig[k].text not in CONFIG.keywords:
                        risk.setdefault(sig[k].text, []).append(k)
            continue
        if i >= 2 and _is(tk, i - 1, '->') and sig[i - 2].kind == 'name' \
                and sig[i - 2].text[:1] in '$@%':
            risk.setdefault(sig[i - 2].text, []).append(i - 2)
        if t.text in safe or t.text[:1] in '$@%':
            continue
        if i >= 1 and sig[i - 1].kind == 'name' and sig[i - 1].text in (
                'sub', 'package', 'use', 'require', 'no'):
            continue
        if i + 1 < n and sig[i + 1].kind == 'name' and sig[i + 1].text[:1] in '$@%':
            risk.setdefault(sig[i + 1].text, []).append(i + 1)
    return risk


def _first_pure(tk, inv_cfg, info, lp, stable, risk):
    sig = tk.sig
    a, b = lp['body']
    for i in range(a, b):
        if sig[i].kind != 'name':
            continue
        if i >= 1 and _is(tk, i - 1, '->', '::', '&'):
            continue
        got = c_like._pure_function(tk, inv_cfg, info, i, stable)
        if got is None:
            continue
        names = got[2]
        if info.risky_outside(names, got[0], got[1]):
            continue
        if any(k < got[0] or k > got[1] for nm in names for k in risk.get(nm, ())):
            continue
        return got
    return None


def _invariant_sites(tk, info, cfg):
    allowed = _pure_allowed(tk, info)
    if not allowed:
        return []
    inv_cfg = replace(cfg, pure=Pure(functions=allowed))
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    unstable = _unstable_names(tk, info)
    risk = _risky_map(tk, info)
    bad_fns = _arg_write_functions(tk, info)
    out = []
    for lp in info.loops:
        i = lp['start']
        if sig[i].text == 'do':
            end = lp['end']
            if end + 2 >= len(sig) or sig[end + 1].kind != 'name' \
                    or sig[end + 1].text not in ('while', 'until') or not _is(tk, end + 2, '('):
                continue
        start = i
        prev = i - 1
        if (prev >= 1 and _is(tk, prev, ':') and sig[prev - 1].kind == 'name'
                and tk.at_line_start(sig[prev - 1].start)
                and sig[prev - 1].text not in ('case', 'default', 'public', 'private', 'protected')):
            start = prev - 1
        elif not c_like._stmt_start(tk, i, cfg):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        fn = info.owner[i]
        if fn is not None and id(fn) in bad_fns:
            continue
        stable = info.stable_names(i) - unstable
        if not stable:
            continue
        call = _first_pure(tk, inv_cfg, info, lp, stable, risk)
        if call is None:
            continue
        line = sig[start].line
        bare = '_ghost_invariant_%d' % line
        if bare in src:
            continue
        usage = '$' + bare
        a, b = call[0], call[1]
        expr = src[sig[a].start:sig[b].end]
        decl_line = cfg.inv_decl.format(alias=bare, expr=expr)
        at = tk.line_start(sig[start].start)
        edits = [(sig[a].start, sig[b].end, usage),
                 (at, at, tk.indent(start) + decl_line + eol)]
        new = rewrite(src, cfg.spec, edits)
        if new is not None:
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant',
                            cfg.reason_invariant, {'invariant_%d' % line: new}))
    return out


def _extra_sites(tk, info, cfg):
    return _regex_sites(tk, info, cfg) + _invariant_sites(tk, info, cfg)


_PACK = make(CONFIG, extra=_extra_sites)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.SPEC, _PACK.discover)
FAMILIES = ('regex', 'invariant')
