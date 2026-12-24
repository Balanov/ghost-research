"""Ruby: build a Regexp once, hoist a pure String method out of a loop.

Two narrow rules. A Regexp.new("...") or Regexp.compile("...") with one
plain string literal inside a method becomes a constant of the enclosing
class or module; a method defined inside another method gets no declaration
because Ruby forbids a constant assignment inside a method. Regexp literals
/.../ are compiled once when the file is parsed, so they are not findings.
A no-argument String method call (downcase, upcase, strip, lstrip, rstrip,
length, size, to_s, to_i, to_f, chomp) on a stable local or parameter inside
a while, until or for loop is hoisted before the loop. Iterator blocks
(each, map) are not treated as loops: their receiver type is not proved.

The lexer reads heredocs, percent literals, symbols, regexps versus division,
nested string interpolation, =begin/=end comments and __END__. Anything it
cannot read raises LexError, so the file is skipped instead of mis-lexed.
"""
import re
from dataclasses import replace

from ..core import CLOSE, OPEN, LexError, Spec
from ..end_like import Block, Construct, Lang, Pure, make

# 'self' is deliberately not a keyword: the engine's method parser needs it as
# the receiver name in 'def self.x'.
KEYWORDS = frozenset('''BEGIN END __ENCODING__ __END__ __FILE__ __LINE__ alias and begin break case
class def defined? do else elsif end ensure false for if in module next nil not or redo rescue retry
return super then true undef unless until when while yield'''.split())

_OPERATORS = ('**=', '<=>', '===', '<<=', '>>=', '&&=', '||=', '...', '&.', '::', '->', '=>', '=~', '!~',
              '==', '!=', '>=', '<=', '&&', '||', '**', '<<', '>>', '+=', '-=', '*=', '/=', '%=', '&=',
              '|=', '^=', '..')

# keywords after which an expression (and so /.../ or ?a) begins
_RX_KEYWORDS = frozenset({'and', 'begin', 'break', 'case', 'do', 'else', 'elsif', 'ensure', 'if', 'in',
                          'next', 'not', 'or', 'rescue', 'return', 'then', 'unless', 'until', 'when',
                          'while', 'yield'})

_IDENT = re.compile(r'[A-Za-z_]\w*')
_PAIRS = {'(': ')', '[': ']', '{': '}', '<': '>'}
_PCT_INTERP = {'q': False, 'Q': True, 'w': False, 'W': True, 'i': False, 'I': True,
               'r': True, 's': False, 'x': True}
_PURE_NAMES = ('downcase', 'upcase', 'strip', 'lstrip', 'rstrip', 'length', 'size', 'to_s', 'to_i',
               'to_f', 'chomp')


def _line(src, i):
    return src.count('\n', 0, i) + 1


def _has_break(src, a, b, continuation=True):
    k = src.find('\n', a, b)
    while k >= 0:
        if not continuation:
            return True
        j = k - 1
        if j >= a and src[j] == '\r':
            j -= 1
        if not (j >= a and src[j] == '\\'):
            return True
        k = src.find('\n', k + 1, b)
    return False


# ---- literal forms ---------------------------------------------------------

def _skip_interp(src, j):
    """Index after the } matching an interpolation whose body starts at j."""
    n = len(src)
    depth = 1
    prev = ''
    while j < n:
        c = src[j]
        if c == '\\':
            prev = src[j + 1] if j + 1 < n else '\\'
            j += 2
            continue
        if c == '$' and j + 1 < n and (src[j + 1] in "!@&~`'+?$*:;,\\/.<>_=" or src[j + 1] == '"'):
            j += 2
            prev = 'x'
            continue
        if c == '"':
            j = _dq_end(src, j)
            prev = '"'
            continue
        if c == "'":
            j = _sq_end(src, j)
            prev = "'"
            continue
        if c == '`':
            j = _bt_end(src, j)
            prev = '`'
            continue
        if c == '{':
            depth += 1
            j += 1
            prev = '{'
            continue
        if c == '}':
            depth -= 1
            j += 1
            if depth == 0:
                return j
            prev = '}'
            continue
        if c == '%':
            got = _percent(src, j)
            if got is not None:
                j = got[0]
                prev = '"'
                continue
        if c == '/' and prev not in (')', ']', '}', '"', "'", '`') \
                and not (prev.isalnum() or prev in '_?!'):
            try:
                j = _regex_end(src, j)
                prev = ')'
                continue
            except LexError:
                pass
        if not c.isspace():
            prev = c
        j += 1
    raise LexError('unterminated interpolation')


def _dq_end(src, i):
    n = len(src)
    j = i + 1
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '"':
            return j + 1
        if c == '#' and j + 1 < n and src[j + 1] in '{@$':
            if src[j + 1] == '{':
                j = _skip_interp(src, j + 2)
            else:
                j += 2
            continue
        j += 1
    raise LexError('unterminated string at line %d' % _line(src, i))


def _sq_end(src, i):
    n = len(src)
    j = i + 1
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == "'":
            return j + 1
        j += 1
    raise LexError('unterminated string at line %d' % _line(src, i))


def _bt_end(src, i):
    n = len(src)
    j = i + 1
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '`':
            return j + 1
        if c == '#' and j + 1 < n and src[j + 1] in '{@$':
            if src[j + 1] == '{':
                j = _skip_interp(src, j + 2)
            else:
                j += 2
            continue
        j += 1
    raise LexError('unterminated command string at line %d' % _line(src, i))


def _percent(src, i):
    """%q %Q %w %W %i %I %r %s %x and bare %(...) string literals."""
    n = len(src)
    j = i + 1
    if j >= n:
        return None
    kind = ''
    interp = True
    if src[j] in 'qQwWiIrxs':
        kind = src[j]
        interp = _PCT_INTERP[kind]
        d = j + 1
    else:
        d = j
    if d >= n:
        return None
    delim = src[d]
    if delim.isalnum() or delim.isspace() or delim in ('=', '\\'):
        return None
    if kind == '' and (delim in ')]}>' or (i >= 1 and src[i - 1] == ':')):
        return None
    line = _line(src, i)
    close = _PAIRS.get(delim)
    k = d + 1
    if close is not None:
        depth = 1
        while k < n:
            c = src[k]
            if c == '\\':
                k += 2
                continue
            if interp and c == '#' and k + 1 < n and src[k + 1] in '{@$':
                if src[k + 1] == '{':
                    k = _skip_interp(src, k + 2)
                else:
                    k += 2
                continue
            if c == delim:
                depth += 1
            elif c == close:
                depth -= 1
                if depth == 0:
                    end = k + 1
                    if kind == 'r':
                        while end < n and src[end].isalpha():
                            end += 1
                    return end, 'string'
            k += 1
        raise LexError('unterminated %% literal at line %d' % line)
    while k < n:
        c = src[k]
        if c == '\\':
            k += 2
            continue
        if interp and c == '#' and k + 1 < n and src[k + 1] in '{@$':
            if src[k + 1] == '{':
                k = _skip_interp(src, k + 2)
            else:
                k += 2
            continue
        if c == delim:
            end = k + 1
            if kind == 'r':
                while end < n and src[end].isalpha():
                    end += 1
            return end, 'string'
        k += 1
    raise LexError('unterminated %% literal at line %d' % line)


def _expr_beg(src, i):
    """True when position i is in expression-begin context (regexp or ?x)."""
    j = i - 1
    while j >= 0 and src[j] in ' \t\r':
        j -= 1
    if j < 0 or src[j] == '\n':
        return True
    c = src[j]
    if c.isalnum() or c in '_?!':
        k = j
        while k >= 0 and (src[k].isalnum() or src[k] in '_?!@$'):
            k -= 1
        word = src[k + 1:j + 1]
        if c == '?' and word == '?':
            return True
        return word in _RX_KEYWORDS
    if c in ')]}"\'`@$':
        return False
    if c == ':' and j + 1 == i:
        return False
    return True


def _regex_end(src, i):
    n = len(src)
    j = i + 1
    in_class = False
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '#' and j + 1 < n and src[j + 1] == '{':
            j = _skip_interp(src, j + 2)
            continue
        if in_class:
            if c == ']':
                in_class = False
        elif c == '[':
            in_class = True
        elif c == '/':
            end = j + 1
            while end < n and src[end] in 'imxouesn':
                end += 1
            return end
        j += 1
    raise LexError('unterminated regexp at line %d' % _line(src, i))


_CHAR_ESC = re.compile(r'\?\\(?:[CM]-)*.')


def _char_lit(src, i):
    n = len(src)
    if i + 1 >= n or not _expr_beg(src, i):
        return None
    c = src[i + 1]
    if c.isspace():
        return None
    if c == '\\':
        m = _CHAR_ESC.match(src, i)
        if m is not None:
            return m.end()
        return min(i + 3, n)
    return i + 2


def _begin_comment(src, i):
    line = _line(src, i)
    pos = src.find('\n', i)
    while pos >= 0:
        start = pos + 1
        if src.startswith('=end', start):
            after = start + 4
            if after >= len(src) or src[after] in ' \t\r\n':
                end = src.find('\n', start)
                return (len(src) if end < 0 else end), 'comment'
        pos = src.find('\n', start)
    raise LexError('unterminated =begin comment at line %d' % line)


def _assigned_before(src, word, pos):
    """A guess, only used to tell a shift after a local from a heredoc argument."""
    if word[:1] in '@$' or word[:1].isupper():
        return True
    head = src[:pos]
    w = re.escape(word)
    bw = r'(?<![A-Za-z0-9_?!@$])' + w + r'(?![A-Za-z0-9_?!])'
    if re.search(bw + r'\s*(?:[+\-*/%&|^]|\*\*|\|\||&&|<<|>>)?=(?![=~>])', head):
        return True
    if re.search(bw + r'\s*,[^=\n]*=(?![=~>])', head):
        return True
    if re.search(r'\|[^|\n]*' + bw + r'[^|\n]*\|', head):
        return True
    if re.search(r'(?m)^\s*for\s+[^\n]*' + bw, head):
        return True
    for m in re.finditer(r'(?m)^\s*def\s+(?:self\.)?[A-Za-z_]\w*[?!]?\s*(\([^)\n]*\))?', head):
        if m.group(1) and re.search(bw, m.group(1)):
            return True
    return False


def _heredoc_context(src, i):
    j = i - 1
    while j >= 0 and src[j] in ' \t\r':
        j -= 1
    if j < 0 or src[j] == '\n':
        return True
    c = src[j]
    if c.isalnum() or c in '_?!':
        k = j
        while k >= 0 and (src[k].isalnum() or src[k] in '_?!@$'):
            k -= 1
        word = src[k + 1:j + 1]
        kk = k
        while kk >= 0 and src[kk] in ' \t':
            kk -= 1
        if kk >= 0 and src[kk] == '.':
            return True
        if word == 'class':
            return False
        if word in _RX_KEYWORDS:
            return True
        if _assigned_before(src, word, k + 1):
            return False
        return True
    if c in ')]}"\'`@$':
        return False
    return True


def _heredoc(src, i, pending):
    n = len(src)
    j = i + 2
    if j >= n:
        return None
    indent = False
    if src[j] in '~-':
        indent = True
        j += 1
    if j >= n:
        return None
    if src[j] in '\'"`':
        q = src[j]
        e = src.find(q, j + 1)
        if e < 0 or '\n' in src[j + 1:e] or e == j + 1:
            return None
        ident = src[j + 1:e]
        opener_end = e + 1
    else:
        m = _IDENT.match(src, j)
        if m is None:
            return None
        ident = m.group()
        opener_end = m.end()
    if not _heredoc_context(src, i):
        return None
    line = _line(src, i)
    if pending:
        nl = src.find('\n', pending[-1]['end'])
        if nl < 0:
            raise LexError('unterminated heredoc at line %d' % line)
        body_start = nl + 1
    else:
        nl = src.find('\n', opener_end)
        if nl < 0:
            raise LexError('unterminated heredoc at line %d' % line)
        body_start = nl + 1
    pos = body_start
    while pos <= n:
        lend = src.find('\n', pos)
        if lend < 0:
            lend = n
        text = src[pos:lend]
        if text.endswith('\r'):
            text = text[:-1]
        matched = (text.strip() == ident) if indent else (text == ident)
        if matched:
            pending.append({'start': body_start, 'end': lend})
            return opener_end, 'string'
        if lend >= n:
            break
        pos = lend + 1
    raise LexError('unterminated heredoc at line %d' % line)


def _make_spec():
    state = {'src': None, 'last': -1, 'pending': []}

    def special(src, i):
        if state['src'] is not src or i <= state['last']:
            state['src'] = src
            state['last'] = -1
            state['pending'] = []
        state['last'] = i
        pending = state['pending']
        if pending and i >= pending[0]['start']:
            return pending.pop(0)['end'], 'string'
        c = src[i]
        if c == '$' and i + 1 < len(src):
            d = src[i + 1]
            if d == '"':
                return i + 2, 'name'
            if d in "!@&~`'+?$*:;,\\/.<>_=":
                return i + 2, 'name'
            if d == '-' and i + 2 < len(src) and (src[i + 2].isalnum() or src[i + 2] == '_'):
                return i + 3, 'name'
        if c == '=' and (i == 0 or src[i - 1] == '\n') and src.startswith('=begin', i):
            if i + 6 >= len(src) or src[i + 6] in ' \t\r\n':
                return _begin_comment(src, i)
        if c == '_' and (i == 0 or src[i - 1] == '\n') and src.startswith('__END__', i):
            if i + 7 >= len(src) or src[i + 7] in '\r\n':
                return len(src), 'comment'
        if c == '<' and src.startswith('<<', i):
            return _heredoc(src, i, pending)
        if c == '%':
            return _percent(src, i)
        if c == '"':
            return _dq_end(src, i), 'string'
        if c == "'":
            return _sq_end(src, i), 'string'
        if c == '`':
            return _bt_end(src, i), 'string'
        if c == '/':
            if _expr_beg(src, i):
                return _regex_end(src, i), 'regex'
            return None
        if c == '?':
            end = _char_lit(src, i)
            if end is not None:
                return end, 'char'
            return None
        return None

    return Spec(line_comments=('#',), block_comments=(), name_start='_@$', name_part='_?!@',
                operators=_OPERATORS, char_literals=False, regex=False, shebang=True,
                keyword_expr=_RX_KEYWORDS, specials=(special,))


# ---- guards and hooks ------------------------------------------------------

_BLOCK_WORDS_BEFORE = frozenset({'then', 'else', 'elsif', 'when', 'do', 'begin', 'ensure', 'rescue',
                                 'and', 'or', 'not', 'in', 'case'})


def _after_symbol(tk, p):
    """True when token index p ends a ':name' / ':sym=' / ':op' symbol literal."""
    sig = tk.sig
    j = p
    while j >= 0 and j > p - 6:
        t = sig[j]
        if j < p and t.end != sig[j + 1].start:
            return False
        if t.kind == 'punct' and t.text == ':':
            if j >= 1 and sig[j - 1].kind == 'punct' and sig[j - 1].text == ':' \
                    and sig[j - 1].end == t.start:
                return False
            return j < p
        if t.kind not in ('name', 'punct'):
            return False
        j -= 1
    return False


def _ruby_block_form(tk, i):
    sig = tk.sig
    src = tk.src
    if i == 0:
        return True
    p_index = i - 1
    while p_index >= 1 and sig[p_index].kind == 'punct' and sig[p_index].text == '\\':
        p_index -= 1
    p = sig[p_index]
    if _has_break(src, p.end, sig[i].start, True):
        return True
    if _after_symbol(tk, p_index):
        return False
    if p.kind == 'punct':
        if p.text == ';':
            return True
        if p.text in (')', ']', '}', '|'):
            return False
        if (i >= 2 and sig[i - 2].kind == 'punct' and sig[i - 2].text == ':'
                and sig[i - 2].end == p.start):
            return False
        return True
    if p.kind == 'name':
        if i >= 2 and sig[i - 2].kind == 'punct' and sig[i - 2].text in ('.', '&.', '::'):
            return False
        return p.text in _BLOCK_WORDS_BEFORE
    return False


def _method_name_end(tk, i):
    """Token index just past the method name of the def at i (with optional receiver)."""
    sig = tk.sig
    n = len(sig)
    j = i + 1
    if j >= n:
        return j

    def after_name(k):
        k += 1
        while k + 1 < n and sig[k].kind == 'punct' and sig[k].text in ('.', '::'):
            nxt = sig[k + 1]
            if nxt.kind == 'name':
                k += 2
                continue
            if (nxt.kind == 'punct' and nxt.text not in OPEN and nxt.text not in CLOSE
                    and nxt.text not in (';', ',', ':', '=')):
                return k + 2
            if nxt.kind == 'punct' and nxt.text == '[':
                k += 2
                break
            return k
        return k

    if sig[j].kind == 'name':
        k = after_name(j)
    elif (j + 1 < n and sig[j].kind == 'punct' and sig[j].text == '['
          and sig[j + 1].kind == 'punct' and sig[j + 1].text == ']'):
        k = j + 2
    else:
        k = j + 1
        if (k < n and sig[k].kind == 'name' and sig[k].text in ('@', '@@')
                and sig[k - 1].end == sig[k].start):
            k += 1
        return k
    if k < n and sig[k].kind == 'punct' and sig[k].text == ']':
        k += 1
    if (k < n and sig[k].kind == 'punct' and sig[k].text == '='
            and sig[k - 1].end == sig[k].start):
        k += 1
    return k


def _endless_def(tk, i):
    """True for 'def name = expr' / 'def name(params) = expr'; only the header is inspected."""
    sig = tk.sig
    src = tk.src
    n = len(sig)
    j = _method_name_end(tk, i)
    if j >= n or _has_break(src, sig[j - 1].end, sig[j].start, True):
        return False
    t = sig[j]
    if t.kind == 'punct' and t.text == '(':
        close = tk.pairs.get(j)
        if close is None:
            return False
        k = close + 1
        if k >= n or _has_break(src, sig[close].end, sig[k].start, True):
            return False
        return sig[k].kind == 'punct' and sig[k].text == '='
    return t.kind == 'punct' and t.text == '='


def _ruby_guard(tk, i, w):
    sig = tk.sig
    n = len(sig)
    t = sig[i]
    if i >= 1 and sig[i - 1].kind == 'punct':
        p = sig[i - 1]
        if p.text in ('.', '&.', '::'):
            return False
        if p.text == ':' and p.end == t.start:
            return False
    if (i + 1 < n and sig[i + 1].kind == 'punct' and sig[i + 1].text == ':'
            and t.end == sig[i + 1].start):
        return False
    if w == 'def':
        return not _endless_def(tk, i)
    if i >= 1 and sig[i - 1].kind == 'name' and sig[i - 1].text == 'def':
        return False
    if w in ('if', 'unless', 'while', 'until'):
        return _ruby_block_form(tk, i)
    return True


def _local_name_ok(name):
    return bool(name) and (name[0] == '_' or name[0].islower())


def _pure_methods(src):
    out = set(_PURE_NAMES)
    for name in _PURE_NAMES:
        pats = (
            r'\bdef\s+(?:self\.|[A-Za-z_]\w*\.)?' + name + r'\b',
            r'\balias(?:_method)?\b[^\n]*\b' + name + r'\b',
            r'\bdefine_method\s*\(?\s*:' + name + r'\b',
        )
        if any(re.search(p, src) for p in pats):
            out.discard(name)
    return frozenset(out)


def _brace_is_block(tk, o):
    sig = tk.sig
    if o + 1 < len(sig) and sig[o + 1].kind == 'punct' and sig[o + 1].text == '|':
        return True
    if o >= 1:
        p = sig[o - 1]
        if _has_break(tk.src, p.end, sig[o].start, True):
            return False
        if p.kind == 'punct' and p.text in (')', ']', '->'):
            return True
        if p.kind == 'name' and p.text not in KEYWORDS:
            return True
    return False


def _construct_guard(tk, info, i):
    """A construct inside a block or lambda is not hoisted out to the class body."""
    for fr in info.blocks:
        if fr['keyword'] == 'do' and fr['start'] < i < fr['close']:
            return False
    sig = tk.sig
    for o, c in tk.pairs.items():
        if o < i < c and sig[o].kind == 'punct' and sig[o].text == '{' and _brace_is_block(tk, o):
            return False
    return True


def _prepare(src):
    return replace(CONFIG, spec=_make_spec(), pure=Pure(methods=_pure_methods(src)))


_NOARG_WORDS = frozenset({'if', 'unless', 'while', 'until', 'rescue', 'and', 'or', 'not', 'in',
                                  'then', 'else', 'elsif', 'when', 'do', 'end'})


def _pure_receiver(tk, info, i):
    """True when name i is the receiver of a trusted no-argument pure method call."""
    pure = info.lang.pure
    if pure is None or not pure.methods:
        return False
    sig = tk.sig
    n = len(sig)
    if i + 2 >= n or sig[i + 2].kind != 'name' or sig[i + 2].text not in pure.methods:
        return False
    if i + 3 < n:
        nxt = sig[i + 3]
        if nxt.kind == 'punct' and nxt.text == '(':
            return i + 4 < n and sig[i + 4].kind == 'punct' and sig[i + 4].text == ')'
        if not _has_break(tk.src, sig[i + 2].end, nxt.start, True):
            if nxt.kind in ('name', 'number', 'string', 'char', 'regex') and not (
                    nxt.text in (info.lang.statement_boundary_words | _NOARG_WORDS)):
                return False
            if nxt.kind == 'punct' and (nxt.text in info.lang.assign_ops
                                        or nxt.text in info.lang.super_assign):
                return False
    return True


def _ruby_risky(tk, info, out):
    sig = tk.sig
    src = tk.src
    n = len(sig)
    skip = set()
    for f in info.functions:
        for k in range(f['start'], min(f['body'][0], n)):
            skip.add(k)
    for i, t in enumerate(sig):
        if t.kind != 'name' or i in skip:
            continue
        name = t.text
        if name in KEYWORDS:
            continue
        nxt = sig[i + 1] if i + 1 < n else None
        if nxt is not None and nxt.kind == 'punct' and nxt.text in ('.', '&.'):
            if not _pure_receiver(tk, info, i):
                out.setdefault(name, []).append(i)
            continue
        if nxt is not None and nxt.kind == 'punct' and nxt.text == '<<':
            out.setdefault(name, []).append(i)
            continue
        prev = sig[i - 1] if i >= 1 else None
        if prev is not None and prev.kind == 'name' and not _has_break(src, prev.end, t.start, True):
            if prev.text in ('yield', 'super') or prev.text not in KEYWORDS:
                out.setdefault(name, []).append(i)
                continue
        if prev is not None and prev.kind == 'punct' and prev.text == ':' \
                and not _has_break(src, prev.end, t.start, True):
            out.setdefault(name, []).append(i)
            continue


def _pipe_close(tk, s, e):
    sig = tk.sig
    depth = 0
    for i in range(s, min(e, len(sig), s + 120)):
        t = sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            if depth == 0:
                return None
            depth -= 1
        elif depth == 0 and t.text == '|':
            return i
    return None


def _param_items(tk, s, e, out):
    sig = tk.sig

    def item(a, b):
        j = a
        while j < b and sig[j].kind == 'punct' and sig[j].text in ('*', '**', '&'):
            j += 1
        if j >= b:
            return
        if sig[j].kind == 'punct' and sig[j].text == '(':
            close = tk.pairs.get(j)
            if close is not None and close < b:
                _param_items(tk, j + 1, close, out)
            return
        if sig[j].kind != 'name' or sig[j].text in KEYWORDS:
            return
        k = j + 1
        if k < b:
            nxt = sig[k]
            if not (nxt.kind == 'punct' and nxt.text in ('=', ':', ',')):
                return
        out.append((sig[j].text, j))

    depth = 0
    start = s
    for i in range(s, e):
        t = sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            depth -= 1
        elif depth == 0 and t.text in (',', ';'):
            item(start, i)
            start = i + 1
    if start < e:
        item(start, e)


def _ruby_decl_hook(tk, info, lang):
    sig = tk.sig
    n = len(sig)
    do_frames = {fr['start']: fr for fr in info.blocks if fr['keyword'] == 'do'}

    def do_scope(idx):
        fr = do_frames.get(idx)
        if fr is None:
            return {'body': (-1, -1), 'func': info.owner[idx]}
        return {'body': (fr['start'], fr['close'] + 1), 'func': info.owner[idx]}

    def brace_scope(o):
        c = tk.pairs.get(o)
        if c is None:
            return {'body': (-1, -1), 'func': info.owner[o]}
        return {'body': (o, c + 1), 'func': info.owner[o]}

    def lambda_scope(k, arrow):
        if k < n and sig[k].kind == 'punct' and sig[k].text == '{':
            return brace_scope(k)
        if k < n and sig[k].kind == 'name' and sig[k].text == 'do':
            return do_scope(k)
        return {'body': (-1, -1), 'func': info.owner[arrow]}

    declared = set()

    def add(items, scope):
        for name, idx in items:
            if idx in declared or not _local_name_ok(name):
                continue
            declared.add(idx)
            info._decl(name, idx, None, scope)

    for i, t in enumerate(sig):
        if t.kind == 'name' and t.text == 'do':
            if i + 1 < n and sig[i + 1].kind == 'punct' and sig[i + 1].text == '|':
                close = _pipe_close(tk, i + 2, n)
                if close is not None:
                    found = []
                    _param_items(tk, i + 2, close, found)
                    add(found, do_scope(i))
        elif t.kind == 'punct' and t.text == '{':
            if i + 1 < n and sig[i + 1].kind == 'punct' and sig[i + 1].text == '|':
                close = _pipe_close(tk, i + 2, tk.pairs.get(i, n))
                if close is not None:
                    found = []
                    _param_items(tk, i + 2, close, found)
                    add(found, brace_scope(i))
        elif t.kind == 'punct' and t.text == '->':
            j = i + 1
            if j < n and sig[j].kind == 'punct' and sig[j].text == '(':
                close = tk.pairs.get(j)
                if close is not None:
                    found = []
                    _param_items(tk, j + 1, close, found)
                    add(found, lambda_scope(close + 1, i))
            else:
                k = j
                depth = 0
                while k < n and k - j < 40:
                    t2 = sig[k]
                    if depth == 0:
                        if (t2.kind == 'punct' and t2.text == '{') or (t2.kind == 'name' and t2.text == 'do'):
                            break
                        if t2.kind == 'punct' and t2.text in CLOSE:
                            break
                        if t2.kind == 'name' and t2.text in KEYWORDS:
                            break
                    if t2.kind == 'punct':
                        if t2.text in OPEN:
                            depth += 1
                        elif t2.text in CLOSE:
                            depth -= 1
                    k += 1
                if k < n and depth == 0 and ((sig[k].kind == 'punct' and sig[k].text == '{')
                                             or (sig[k].kind == 'name' and sig[k].text == 'do')):
                    found = []
                    _param_items(tk, j, k, found)
                    add(found, lambda_scope(k, i))


# ---- rules -----------------------------------------------------------------

_RX_REASON = ('Build the same Regexp once and share it. A Regexp keeps no state between matches, so '
              'one constant is safe, but check start-up cost and note that an invalid pattern now raises '
              'when the class loads instead of at the first call.')

CONSTRUCTS = tuple(
    Construct('regex', 'pattern', (('Regexp', '.', callee),),
              '{alias} = {callee}({args})', _RX_REASON,
              decl_top='{alias} = {callee}({args})', local_decl=None, scope='member',
              arg_counts=(1,), arg=0)
    for callee in ('new', 'compile')
)

BLOCKS = (
    Block('def', kind='function', line_header=True, header_required=False),
    Block('class', kind='type', line_header=True, header_required=False),
    Block('module', kind='type', line_header=True, header_required=False),
    Block('if', kind='block', line_header=True, header_required=False),
    Block('unless', kind='block', line_header=True, header_required=False),
    Block('while', kind='loop', header=('do',), line_header=True, header_required=False),
    Block('until', kind='loop', header=('do',), line_header=True, header_required=False),
    Block('for', kind='loop', header=('do',), line_header=True, header_required=False),
    Block('case', kind='block', line_header=True, header_required=False),
    Block('begin', kind='block', line_header=True, header_required=False),
    Block('do', kind='block', line_header=True, header_required=False),
)

_PLAIN_START = ('"', "'", '%')


def _plain_literal(tok):
    if tok.kind != 'string':
        return False
    text = tok.text
    if not text or text.startswith('<<'):
        return False
    if text[0] == "'":
        return True
    if text[0] == '"':
        return not _has_interpolation(text[1:-1])
    if text[0] == '%':
        if len(text) < 3:
            return False
        kind = text[1]
        if kind == 'q':
            return True
        if kind == 'Q':
            return not _has_interpolation(text[2:])
        if kind.isalpha():
            return False
        return not _has_interpolation(text[1:])
    return False


def _has_interpolation(text):
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '\\':
            i += 2
            continue
        if c == '#' and i + 1 < n and text[i + 1] in '{@$':
            return True
        i += 1
    return False


CONFIG = Lang(
    code='ruby', name='Ruby', extensions=('.rb',), spec=_make_spec(), keywords=KEYWORDS,
    blocks=BLOCKS, opener_guard=_ruby_guard,
    type_keywords=frozenset({'class', 'module'}),
    function_keywords=('def',), function_name_ops=('.',), function_parens='optional',
    for_keywords=('for',), for_in_words=('in',),
    implicit_locals=True, local_name_ok=_local_name_ok, decl_hook=_ruby_decl_hook,
    line_continuation=True, header_separator_punct=(';',),
    asi=True,
    statement_boundary_words=frozenset({'end', 'else', 'elsif', 'when', 'then', 'do', 'begin',
                                        'ensure', 'rescue', 'in'}),
    statement_boundary_punct=frozenset({'|', '{'}),
    literal_keywords=frozenset({'true', 'false', 'nil'}),
    assign_ops=frozenset({'=', '+=', '-=', '*=', '/=', '%=', '**=', '||=', '&&=', '&=', '|=', '^=',
                          '<<=', '>>='}),
    multi_assign=True, member_write_unstable=True,
    mutation_via_call=True, risky_hook=_ruby_risky,
    qualifiers=('.', '&.', '::'), call_quals=('.', '&.'),
    stable_lexical=True, invariant_owner_match=True,
    constructs=CONSTRUCTS,
    plain_literal=_plain_literal, allow_qualified_construct=False, function_name_any=True,
    construct_guard=_construct_guard,
    pure=Pure(methods=frozenset(_PURE_NAMES)),
    bare_pure_methods=True,
    inv_decl='{alias} = {expr}',
    alias='GHOST_{KIND}_{line}_{col}',
    reason_invariant=('Hoist the same pure String method call out of the loop so it is evaluated once. '
                      'Check that the receiver is not changed or mutated in the loop, that the receiver '
                      'is really the expected type, and that no exception or method override depends on '
                      'when it runs.'),
)

_PACK = make(CONFIG, prepare=_prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
