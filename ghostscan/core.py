"""Shared scaffolding for GHOST's syntactic checks on sources other than Python.

A language module lexes a file, looks for a few narrow shapes and returns
hypotheses in the same form as the published Python engine: a Site whose
variants are complete rewritten sources. Nothing here imports or runs the
scanned project.
"""
from __future__ import annotations

import difflib
import re
import string
from dataclasses import dataclass

OPEN = {'(': ')', '[': ']', '{': '}', '${': '}'}
CLOSE = {')': '(', ']': '[', '}': '{'}
_PUNCT = frozenset(string.punctuation)
_WS = re.compile(r'\s+')
_NUM = re.compile(r'(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+'
                  r'|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?)[a-zA-Z_]*')


@dataclass
class Site:
    name: str
    line: int
    family: str
    reason: str
    variants: dict


@dataclass(frozen=True)
class Tok:
    kind: str      # ws | comment | string | regex | char | number | name | punct
    text: str
    start: int
    end: int
    line: int


class LexError(ValueError):
    """A literal or comment is left open, or a character cannot start a token."""


class StructureError(ValueError):
    """Brackets, parentheses and braces do not balance."""


def patch(path, old, new):
    return ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        'a/' + path, 'b/' + path, n=3))


def apply_edits(src, edits):
    for start, end, text in sorted(edits, reverse=True):
        src = src[:start] + text + src[end:]
    return src


def eol_of(src):
    crlf = src.count('\r\n')
    return '\r\n' if crlf and crlf * 2 >= src.count('\n') else '\n'


@dataclass(frozen=True)
class Spec:
    line_comments: tuple = ()
    block_comments: tuple = ()        # (open, close, nested)
    name_start: str = '_'
    name_part: str = '_'
    operators: tuple = ()
    char_literals: bool = False
    regex: bool = False
    template: bool = False
    raw_backtick: bool = False
    shebang: bool = False
    keyword_expr: frozenset = frozenset()
    regex_after_paren: frozenset = frozenset()
    specials: tuple = ()               # callables (src, i) -> (end, kind) for literal forms of one language
    unsupported: tuple = ()            # callables (src, i) -> bool for literals this lexer cannot read


class Lexer:
    """Configurable tokenizer. It never guesses: text it cannot classify ends the scan."""

    def __init__(self, spec):
        self.spec = spec
        first = '[^\\W\\d]' + ('|[' + re.escape(spec.name_start) + ']' if spec.name_start else '')
        self._name = re.compile('(?:' + first + ')[\\w' + re.escape(spec.name_part) + ']*')
        self._ops = {}
        for op in sorted(set(spec.operators), key=len, reverse=True):
            self._ops.setdefault(op[0], []).append(op)
        self._line = tuple(sorted(spec.line_comments, key=len, reverse=True))
        self._block = tuple(sorted(spec.block_comments, key=lambda b: len(b[0]), reverse=True))

    def lex(self, src):
        spec = self.spec
        toks = []
        open_of = {}
        parens = []
        tstack = []
        prev = None
        i, n, line = 0, len(src), 1
        if spec.shebang and src.startswith('#!'):
            end = src.find('\n')
            end = n if end < 0 else end
            toks.append(Tok('comment', src[:end], 0, end, 1))
            i = end
        in_template = False
        while i < n:
            if in_template:
                j = i
                while j < n:
                    c = src[j]
                    if c == '\\':
                        j += 2
                    elif c == '`' or (c == '$' and j + 1 < n and src[j + 1] == '{'):
                        break
                    else:
                        j += 1
                if j >= n:
                    raise LexError('unterminated template at line %d' % line)
                if j > i:
                    text = src[i:j]
                    toks.append(Tok('string', text, i, j, line))
                    line += text.count('\n')
                if src[j] == '`':
                    tok = Tok('punct', '`', j, j + 1, line)
                    tstack.pop()
                    in_template = False
                else:
                    tok = Tok('punct', '${', j, j + 2, line)
                    tstack[-1][1] = 0
                    in_template = False
                toks.append(tok)
                prev = tok
                i = tok.end
                continue
            c = src[i]
            m = _WS.match(src, i)
            if m:
                text = m.group()
                toks.append(Tok('ws', text, i, m.end(), line))
                line += text.count('\n')
                i = m.end()
                continue
            hit = self._comment(src, i, line)
            if hit is not None:
                end, text = hit
                toks.append(Tok('comment', text, i, end, line))
                line += text.count('\n')
                i = end
                continue
            for check in spec.unsupported:
                if check(src, i):
                    raise LexError('unsupported literal at line %d' % line)
            tok = None
            for special in spec.specials:
                hit = special(src, i)
                if hit is not None:
                    tok = Tok(hit[1], src[i:hit[0]], i, hit[0], line)
                    break
            if tok is not None:
                pass
            elif c == '`' and (spec.template or spec.raw_backtick):
                if spec.raw_backtick:
                    end = src.find('`', i + 1)
                    if end < 0:
                        raise LexError('unterminated raw string at line %d' % line)
                    tok = Tok('string', src[i:end + 1], i, end + 1, line)
                else:
                    tok = Tok('punct', '`', i, i + 1, line)
                    tstack.append(['t', 0])
                    in_template = True
            elif c in '"\'':
                if c == "'" and spec.char_literals:
                    end = self._char_end(src, i, line)
                    tok = Tok('char', src[i:end], i, end, line)
                else:
                    end = self._string_end(src, i, c, line)
                    tok = Tok('string', src[i:end], i, end, line)
            elif c == '/' and spec.regex and self._regex_start(prev, toks, open_of):
                end = self._regex_end(src, i)
                if end is not None:
                    tok = Tok('regex', src[i:end], i, end, line)
            if tok is None and (c.isdigit() or (c == '.' and i + 1 < n and src[i + 1].isdigit())):
                m = _NUM.match(src, i)
                if m:
                    tok = Tok('number', m.group(), i, m.end(), line)
            if tok is None:
                m = self._name.match(src, i)
                if m:
                    tok = Tok('name', m.group(), i, m.end(), line)
            if tok is None:
                op = None
                for cand in self._ops.get(c, ()):
                    if src.startswith(cand, i):
                        op = cand
                        break
                if op is None:
                    if c not in _PUNCT:
                        raise LexError('unexpected character %r at line %d' % (c, line))
                    op = c
                tok = Tok('punct', op, i, i + len(op), line)
            toks.append(tok)
            line += tok.text.count('\n')
            i = tok.end
            if tok.kind == 'punct':
                if tok.text == '(':
                    parens.append(len(toks) - 1)
                elif tok.text == ')' and parens:
                    open_of[len(toks) - 1] = parens.pop()
                if spec.template and tstack:
                    if tok.text == '{':
                        tstack[-1][1] += 1
                    elif tok.text == '}':
                        if tstack[-1][1] == 0:
                            in_template = True
                        else:
                            tstack[-1][1] -= 1
            prev = tok
        if in_template or tstack:
            raise LexError('unterminated template')
        return toks

    def _comment(self, src, i, line):
        for marker in self._line:
            if src.startswith(marker, i):
                end = src.find('\n', i)
                end = len(src) if end < 0 else end
                return end, src[i:end]
        for op, cl, nested in self._block:
            if not src.startswith(op, i):
                continue
            if not nested:
                end = src.find(cl, i + len(op))
                if end < 0:
                    raise LexError('unterminated comment at line %d' % line)
                end += len(cl)
                return end, src[i:end]
            depth = 1
            j = i + len(op)
            while j < len(src):
                if src.startswith(op, j):
                    depth += 1
                    j += len(op)
                elif src.startswith(cl, j):
                    depth -= 1
                    j += len(cl)
                    if depth == 0:
                        return j, src[i:j]
                else:
                    j += 1
            raise LexError('unterminated comment at line %d' % line)
        return None

    @staticmethod
    def _string_end(src, i, quote, line):
        j = i + 1
        n = len(src)
        while j < n:
            c = src[j]
            if c == '\\':
                j += 2
            elif c == quote:
                return j + 1
            elif c == '\n':
                break
            else:
                j += 1
        raise LexError('unterminated string at line %d' % line)

    @staticmethod
    def _char_end(src, i, line):
        n = len(src)
        j = i + 1
        if j < n and src[j] == '\\':
            j += 1
            if j < n and (src[j] in 'xuU' or src[j].isdigit()):
                while j < n and src[j].isalnum():
                    j += 1
            else:
                j += 1
        else:
            j += 1
        if j < n and src[j] == "'":
            return j + 1
        raise LexError('unterminated rune at line %d' % line)

    def _regex_start(self, prev, toks, open_of):
        if prev is None:
            return True
        if prev.kind == 'punct':
            if prev.text == ')':
                k = len(toks) - 1
                while k >= 0 and toks[k].kind in ('ws', 'comment'):
                    k -= 1
                op = open_of.get(k)
                if not op:
                    return False
                k = op - 1
                while k >= 0 and toks[k].kind in ('ws', 'comment'):
                    k -= 1
                return k >= 0 and toks[k].kind == 'name' and toks[k].text in self.spec.regex_after_paren
            return prev.text != ']'
        if prev.kind == 'name':
            return prev.text in self.spec.keyword_expr
        return False

    @staticmethod
    def _regex_end(src, i):
        j = i + 1
        n = len(src)
        in_class = False
        while j < n:
            c = src[j]
            if c == '\\':
                j += 2
                continue
            if c == '\n':
                return None
            if in_class:
                if c == ']':
                    in_class = False
            elif c == '[':
                in_class = True
            elif c == '/':
                k = j + 1
                while k < n and src[k].isalpha():
                    k += 1
                return k
            j += 1
        return None


class Tokens:
    """Significant tokens with paired brackets and source offsets."""

    def __init__(self, src, toks):
        self.src = src
        self.all = toks
        self.sig = []
        self.where = []
        for k, t in enumerate(toks):
            if t.kind not in ('ws', 'comment'):
                self.sig.append(t)
                self.where.append(k)
        self.pairs = {}
        self.open_of = {}
        stack = []
        for i, t in enumerate(self.sig):
            if t.kind != 'punct':
                continue
            if t.text in OPEN:
                stack.append(i)
            elif t.text in CLOSE:
                if not stack:
                    raise StructureError('unexpected %s at line %d' % (t.text, t.line))
                o = stack.pop()
                if OPEN[self.sig[o].text] != t.text:
                    raise StructureError('mismatched %s at line %d' % (t.text, t.line))
                self.pairs[o] = i
                self.open_of[i] = o
        if stack:
            t = self.sig[stack[-1]]
            raise StructureError('unclosed %s at line %d' % (t.text, t.line))

    def closer(self, i):
        return self.pairs[i]

    def opener(self, i):
        return self.open_of[i]

    def text(self, a, b):
        return self.src[self.sig[a].start:self.sig[b].end]

    def line_start(self, pos):
        return self.src.rfind('\n', 0, pos) + 1

    def at_line_start(self, pos):
        return not self.src[self.line_start(pos):pos].strip()

    def col(self, i):
        pos = self.sig[i].start
        return pos - self.line_start(pos) + 1

    def indent(self, i):
        pos = self.sig[i].start
        return self.src[self.line_start(pos):pos]


_CONTINUATION = frozenset({'else', 'catch', 'finally'})


def toplevel_statement_start(tk, k):
    """Index of the first token of the depth-0 statement that contains token k."""
    sig = tk.sig
    depth = 0
    start = 0
    for i in range(k):
        t = tk.sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            depth -= 1
            if depth == 0 and t.text == '}':
                nxt = sig[i + 1] if i + 1 < len(sig) else None
                if (nxt is not None and nxt.kind == 'name'
                        and (nxt.text in _CONTINUATION or (nxt.text == 'while' and sig[start].text == 'do'))):
                    continue
                start = i + 1
        elif t.text == ';' and depth == 0:
            start = i + 1
    return start


_BLOCK_BEFORE = frozenset({')', '}', '{', ';', '=>', ']'})
# Keywords that can stand before an object literal, so a brace after them is not a block.
_OBJECT_BEFORE = frozenset({'return', 'yield', 'await', 'default', 'import', 'typeof', 'void', 'delete',
                            'new', 'in', 'of', 'instanceof', 'case', 'throw', 'const', 'let', 'var',
                            'function', 'class', 'if', 'while', 'for', 'switch', 'catch', 'with',
                            'export', 'extends'})


def _is_block_open(sig, i, ts=False):
    """True when the brace at i opens a block rather than an object literal."""
    if i == 0:
        return True
    p = sig[i - 1]
    if p.kind == 'punct':
        return p.text in _BLOCK_BEFORE
    if p.kind == 'name':
        return p.text not in _OBJECT_BEFORE or (ts and p.text == 'void')
    return False


def statement_start(tk, k, ts=False):
    """Index of the first token of the statement inside a block that contains token k."""
    sig = tk.sig
    depth = 0
    for i in range(k - 1, -1, -1):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x in CLOSE:
            depth += 1
        elif x in OPEN:
            if depth == 0:
                if x == '{' and _is_block_open(sig, i, ts):
                    return i + 1
                continue
            depth -= 1
        elif x == ';' and depth == 0:
            return i + 1
    return 0


def statement_end(tk, s):
    """Index just past the statement that starts at s: a semicolon or the enclosing block."""
    depth = 0
    for i in range(s, len(tk.sig)):
        t = tk.sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            if depth == 0:
                return i
            depth -= 1
        elif t.text == ';' and depth == 0:
            return i + 1
    return len(tk.sig)


def insert_offset(tk, s, shebang=False):
    """Line offset where a new top-level statement goes, before comments attached to statement s."""
    all_tokens = tk.all
    k = tk.where[s]
    pos = all_tokens[k].start
    j = k - 1
    while j >= 0 and all_tokens[j].kind in ('ws', 'comment'):
        cur = all_tokens[j]
        if cur.kind == 'comment':
            nxt = all_tokens[j + 1]
            gap = nxt.text if nxt.kind == 'ws' else ''
            if gap.count('\n') <= 1 and tk.at_line_start(cur.start):
                pos = cur.start
        j -= 1
    first = all_tokens[0] if all_tokens else None
    if (shebang and pos == 0 and first is not None and first.kind == 'comment'
            and first.start == 0 and first.text.startswith('#!')):
        pos = first.end + (1 if tk.src[first.end:first.end + 1] == '\n' else 0)
    return tk.line_start(pos)


def is_punct(tk, i, *texts):
    return 0 <= i < len(tk.sig) and tk.sig[i].kind == 'punct' and tk.sig[i].text in texts


def name_at(tk, i):
    return tk.sig[i].text if 0 <= i < len(tk.sig) and tk.sig[i].kind == 'name' else None


def split_args(tk, a, b):
    """Token ranges [s, e) of the arguments between an opening paren and its closer."""
    if b <= a:
        return []
    out = []
    depth = 0
    s = a
    for i in range(a, b):
        t = tk.sig[i]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            depth -= 1
        elif t.text == ',' and depth == 0:
            if i == s:
                return None
            out.append((s, i))
            s = i + 1
    if s == b:
        return None
    out.append((s, b))
    return out


def owners(tk, items):
    """For every significant token, the innermost item whose body range contains it."""
    n = len(tk.sig)
    owner = [None] * n
    starts = {}
    for item in items:
        starts.setdefault(item['body'][0], []).append(item)
    for group in starts.values():
        group.sort(key=lambda f: f['body'][1] - f['body'][0], reverse=True)
    stack = []
    for i in range(n):
        while stack and stack[-1]['body'][1] <= i:
            stack.pop()
        for item in starts.get(i, ()):
            stack.append(item)
        owner[i] = stack[-1] if stack else None
    return owner


def rewrite(src, spec, edits):
    """Apply edits and keep the result only when it lexes and its brackets balance."""
    new = apply_edits(src, edits)
    try:
        Tokens(new, Lexer(spec).lex(new))
    except (LexError, StructureError):
        return None
    return new
