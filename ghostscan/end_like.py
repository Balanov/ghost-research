"""End-keyword language engine: one configuration per language, two narrow checks.

construct: a stateless object built from literal arguments inside a function.
invariant: a pure call on a name that nothing in the file changes.

Both rules and the safety checks are the same as ghostscan.c_like. The block
structure is different: a block opens with a configured keyword (or a keyword
followed by a header separator such as `then` or `do`) and closes with a
configured keyword instead of a brace. A language is described by an `EndLang`
configuration: its Block forms, function syntax, loop header, declarations,
parameter style and pure calls. When the block structure cannot be read
without guessing, StructureError is raised and the file is skipped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from types import SimpleNamespace

from .c_like import Construct, Pure
from .core import (CLOSE, OPEN, LexError, Lexer, Site, Spec, StructureError, Tokens, eol_of,
                   insert_offset, is_punct as _is, name_at as _name, owners, rewrite,
                   split_args as _split_args)

__all__ = ['Block', 'Construct', 'Lang', 'Pure', 'StructureError', 'make']

_TYPE_MODIFIERS = frozenset({'final', 'const', 'volatile', 'static', 'unsigned', 'signed', 'mutable',
                             'readonly', 'ref', 'out', 'in', 'params', 'public', 'private', 'protected',
                             'internal', 'extern', 'register', 'auto', 'thread_local', 'constexpr',
                             'explicit', 'inline', 'virtual', 'override', 'sealed', 'abstract',
                             'required', 'lateinit', 'memory', 'storage', 'calldata', 'var'})


@dataclass(frozen=True)
class Block:
    """One keyword that opens a block in an end-keyword language.

    keyword: the opening word.
    kind: 'block' | 'loop' | 'function' | 'type' (type bodies are class/module-like).
    closer: keyword that closes this block when it is not Lang.end_keyword
            (Lua repeat ... until).
    header: keywords that end the header and start the body ('then', 'do').
    header_required: when True the header separator must appear before the closer.
    line_header: when True the header may also end at a line break; used for
                 optional separators and Ruby-style line-terminated headers.
    continuations: keywords continuing the block (elseif, else, elsif, when, ...).
    reopen: continuation keywords that start another header (elseif waits for then).
    """
    keyword: str
    kind: str = 'block'
    closer: str | None = None
    header: tuple = ()
    header_required: bool = True
    line_header: bool = False
    continuations: tuple = ()
    reopen: tuple = ()


@dataclass(frozen=True)
class Lang:
    """Configuration of one end-keyword language.

    blocks / end_keyword / type_keywords / opener_guard: block grammar (see Block).
    function_keywords / function_prefixes / function_name_ops / function_bindings /
    function_parens: definitions, including assigned `x = <keyword>` bindings.
    for_keywords / for_in_words: loop headers that declare variables.
    decl_keywords / decl_attributes / decl_colon_types / param_style / implicit_locals /
    decl_hook: declarations; decl_hook(tk, info, lang) may call info._decl(name, idx, typ, scope).
    asi / statement_boundary_words / literal_keywords / label_style: where a loop may start.
    assign_ops / super_assign / incdec / address_of / member_write_unstable / multi_assign /
    brace_is_table: writes; brace_is_table ignores table-constructor fields inside { }.
    mutation_via_call / bang_calls / control / qualifiers / call_quals: call safety and names.
    stable_lexical: a declaration must be top-level or in a function enclosing the loop.
    constructs / pure / inv_decl / alias / reason_invariant: rules and templates.
    make(prepare, extra) mirrors c_like.
    """
    code: str
    name: str
    extensions: tuple
    spec: Spec
    keywords: frozenset
    skip_dirs: tuple = ()
    end_keyword: str = 'end'
    blocks: tuple = ()
    opener_guard: object = None
    type_keywords: frozenset = frozenset()
    function_keywords: tuple = ()
    function_prefixes: tuple = ()
    function_name_ops: tuple = ('.', ':')
    function_parens: bool | str = True   # True | False | 'optional' (parens when present)
    function_bindings: tuple = ('=', ':')
    for_keywords: tuple = ('for',)
    for_in_words: tuple = ('in',)
    decl_keywords: tuple = ()
    decl_attributes: bool = False
    decl_colon_types: bool = False
    param_style: str = 'plain'
    implicit_locals: bool = False
    local_name_ok: object = None      # local_name_ok(name) filters implicit local declarations
    decl_hook: object = None
    asi: bool = True
    statement_boundary_words: frozenset = frozenset()
    statement_boundary_punct: frozenset = frozenset()
    line_continuation: bool = False   # a backslash before a newline keeps a header open
    header_separator_punct: tuple = ()  # punctuation that also ends a line_header header
    literal_keywords: frozenset = frozenset({'true', 'false', 'nil', 'null'})
    label_style: str | None = None
    assign_ops: frozenset = frozenset({'='})
    super_assign: frozenset = frozenset()
    incdec: frozenset = frozenset()
    address_of: bool | str = False
    member_write_unstable: bool = False
    multi_assign: bool = False
    brace_is_table: bool = False
    mutation_via_call: bool = False
    bang_calls: bool = False
    risky_hook: object = None         # risky_hook(tk, info, out) adds language-specific call risks
    control: frozenset = frozenset()
    qualifiers: tuple = ('.', '::', '->', '?.')
    call_quals: tuple = ('.', '::', '->')
    stable_lexical: bool = False
    invariant_owner_match: bool = False  # the call must belong to the loop's own function
    function_name_any: bool = False      # the name after a function keyword may be a keyword
    construct_guard: object = None       # callable(tk, info, index) -> False to skip a construct site
    constructs: tuple = ()
    plain_literal: object = None      # plain_literal(tok) rejects interpolated or non-plain strings
    allow_qualified_construct: bool = True  # a construct form may follow a qualifier
    pure: Pure | None = None
    bare_pure_methods: bool = False   # receiver.method without parentheses is a call too
    inv_decl: str = 'local {alias} = {expr}'
    alias: str = '_ghost_{kind}_{line}_{col}'
    reason_invariant: str = ('Candidate invariant. Check empty iterables, null values, exceptions, type, '
                             'mutation and side effects before hoisting.')


# ---- block structure --------------------------------------------------------

def _has_break(src, a, b, continuation=False):
    """True when src[a:b] has a newline that ends a line (not a backslash continuation)."""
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


def _parse_blocks(tk, lang):
    """Match every block opener with its closer; returns (frames, kind_at)."""
    sig = tk.sig
    src = tk.src
    n = len(sig)
    forms = {b.keyword: b for b in lang.blocks}
    end_word = lang.end_keyword
    closers = {b.closer for b in lang.blocks if b.closer}
    continuations = {w for b in lang.blocks for w in b.continuations}
    headers = {w for b in lang.blocks for w in b.header}
    structure = set(forms) | headers | continuations | closers | {end_word}
    stack = []
    frames = []
    kind_at = [None] * n

    def kind_now():
        for frame in reversed(stack):
            if frame['kind'] in ('func', 'type'):
                return frame['kind']
        return None

    def close(frame, i):
        stack.pop()
        frame['close'] = i
        bs = frame['body_start']
        frame['body'] = (bs, i) if bs is not None else (i, i)
        frames.append(frame)

    for i, t in enumerate(sig):
        kind_at[i] = kind_now()
        if stack:
            top = stack[-1]
            if top['state'] == 'header' and top['line_header'] and i > 0:
                prev_tok = sig[i - 1]
                if ((prev_tok.kind == 'punct' and prev_tok.text in lang.header_separator_punct)
                        or _has_break(src, prev_tok.end, t.start, lang.line_continuation)):
                    top['state'] = 'body'
                    top['body_start'] = i
                    kind_at[i] = kind_now()
        if t.kind != 'name':
            continue
        w = t.text
        top = stack[-1] if stack else None
        if top is not None and top['state'] == 'header' and w in top['header']:
            top['state'] = 'body'
            top['sep'] = i
            top['body_start'] = i + 1
            continue
        if w in structure and lang.opener_guard is not None and not lang.opener_guard(tk, i, w):
            continue
        if top is not None and w in top['continuations']:
            if w in top['reopen']:
                top['state'] = 'header'
                top['sep'] = None
                top['body_start'] = None
            else:
                if top['state'] == 'header':
                    top['state'] = 'body'
                    if top['body_start'] is None:
                        top['body_start'] = i + 1
            continue
        if w in closers:
            if top is None or top['closer'] != w:
                raise StructureError('unexpected %s at line %d' % (w, t.line))
            if top['state'] == 'header' and top['required']:
                raise StructureError('missing header of %s before %s at line %d'
                                     % (top['keyword'], w, t.line))
            close(top, i)
            continue
        if w == end_word:
            if top is None or top['closer'] != end_word:
                raise StructureError('unexpected %s at line %d' % (w, t.line))
            if top['state'] == 'header' and top['required']:
                raise StructureError('missing header of %s before %s at line %d'
                                     % (top['keyword'], w, t.line))
            close(top, i)
            continue
        form = forms.get(w)
        if form is not None:
            kind = form.kind
            if w in lang.type_keywords:
                kind = 'type'
            elif kind == 'function':
                kind = 'func'
            frame = {'keyword': w, 'start': i, 'kind': kind, 'closer': form.closer or end_word,
                     'header': form.header, 'required': form.header_required,
                     'line_header': form.line_header, 'reopen': form.reopen,
                     'continuations': form.continuations, 'sep': None, 'state': 'body',
                     'body_start': i + 1, 'close': None}
            if form.header or form.line_header:
                frame['state'] = 'header'
                frame['body_start'] = None
            stack.append(frame)
            continue
        if w in structure:
            raise StructureError('unexpected %s at line %d' % (w, t.line))
    if stack:
        fr = stack[-1]
        raise StructureError('unclosed %s at line %d' % (fr['keyword'], sig[fr['start']].line))
    frames.sort(key=lambda f: f['start'])
    return frames, kind_at


def _functions(tk, lang, by_start):
    """Function definitions: keyword, optional qualified/method name, params, body to its closer."""
    sig = tk.sig
    n = len(sig)
    out = []
    for i, t in enumerate(sig):
        if t.kind != 'name' or t.text not in lang.function_keywords:
            continue
        if lang.opener_guard is not None and not lang.opener_guard(tk, i, t.text):
            continue
        j = i + 1
        names = []
        seps = []
        if j < n and sig[j].kind == 'name' and (lang.function_name_any or sig[j].text not in lang.keywords):
            names.append(sig[j].text)
            j += 1
            while (j + 1 < n and sig[j].kind == 'punct' and sig[j].text in lang.function_name_ops
                   and sig[j + 1].kind == 'name' and sig[j + 1].text not in lang.keywords):
                seps.append(sig[j].text)
                names.append(sig[j + 1].text)
                j += 2
        if lang.function_parens == 'optional' and not _is(tk, j, '('):
            k = j
            line = t.line
            while k < n and sig[k].line == line and not _is(tk, k, ';'):
                k += 1
            params = (j, k)
            p_close = k - 1 if k > j else j - 1
        elif lang.function_parens:
            if j >= n or not _is(tk, j, '('):
                raise StructureError('function without a parameter list at line %d' % t.line)
            p_open = j
            p_close = tk.closer(p_open)
            params = (p_open + 1, p_close)
        else:
            k = j
            line = t.line
            while k < n and sig[k].line == line and not _is(tk, k, ';'):
                k += 1
            params = (j, k)
            p_close = k - 1 if k > j else i
        block = by_start.get(i)
        if block is None:
            raise StructureError('function without a block at line %d' % t.line)
        if names:
            name = names[-1]
            if len(names) > 1:
                full = names[0] + ''.join(seps[k] + names[k + 1] for k in range(len(names) - 1))
                qual = names[0] + ''.join(seps[k] + names[k + 1] for k in range(len(names) - 2))
            else:
                full = name
                qual = None
        else:
            k = i - 1
            if (k >= 2 and sig[k].kind == 'punct' and sig[k].text in lang.function_bindings
                    and sig[k - 1].kind == 'name' and sig[k - 1].text not in lang.keywords):
                name = sig[k - 1].text
                full, qual = name, None
            else:
                name, full, qual = 'anonymous', None, None
        start = i
        if i >= 1 and sig[i - 1].kind == 'name' and sig[i - 1].text in lang.function_prefixes:
            start = i - 1
        out.append({'name': name, 'full_name': full, 'qual': qual, 'start': start, 'keyword': i,
                    'params': params, 'body': (p_close + 1, block['close']),
                    'body_open': p_close, 'block': block})
    return out


def _loops(frames):
    out = []
    for fr in frames:
        if fr['kind'] != 'loop':
            continue
        body = fr['body']
        header_end = fr['sep'] if fr['sep'] is not None else body[0]
        out.append({'start': fr['start'], 'body': body, 'end': fr['close'],
                    'closer': fr['closer'], 'header_end': header_end, 'keyword': fr['keyword']})
    return out


def _type_name(text):
    if not text:
        return None
    words = re.findall(r'[A-Za-z_]\w*', text)
    while words and words[0] in _TYPE_MODIFIERS:
        words.pop(0)
    if not words:
        return None
    if '.' in text or '::' in text:
        tail = re.split(r'::', text)[-1] if '::' in text else text.rsplit('.', 1)[-1]
        m = re.match(r'\s*([A-Za-z_]\w*)', tail)
        return m.group(1) if m else words[-1]
    return words[0]


def _matches(tk, i, toks):
    sig = tk.sig
    if i + len(toks) > len(sig):
        return False
    return all(sig[i + k].text == t for k, t in enumerate(toks))


# ---- declarations and writes -----------------------------------------------

def _param_item(tk, lang, s, e):
    sig = tk.sig
    if s >= e:
        return None
    style = lang.param_style
    if style == 'plain':
        j = s
        while j < e and sig[j].kind == 'punct' and sig[j].text in ('*', '**', '&', '...'):
            j += 1
        if j < e and sig[j].kind == 'name' and sig[j].text not in lang.keywords:
            return (sig[j].text, j, None)
        return None
    if style == 'name_colon':
        j = s
        if j >= e or sig[j].kind != 'name' or sig[j].text in lang.keywords:
            return None
        name, idx = sig[j].text, j
        typ = None
        if j + 1 < e and _is(tk, j + 1, ':'):
            k = j + 2
            depth = 0
            while k < e:
                x = sig[k]
                if x.kind == 'punct':
                    if x.text in OPEN:
                        depth += 1
                    elif x.text in CLOSE:
                        depth -= 1
                    elif depth == 0 and x.text in ('=', ','):
                        break
                k += 1
            typ = tk.text(j + 2, k - 1) if k > j + 2 else None
        return (name, idx, typ)
    # type_first: last name at depth 0 before '='
    depth = 0
    last = None
    for k in range(s, e):
        t = sig[k]
        if t.kind == 'punct':
            if t.text in OPEN:
                depth += 1
            elif t.text in CLOSE:
                depth -= 1
            elif depth == 0 and t.text == '=':
                break
        elif t.kind == 'name' and depth == 0 and t.text not in lang.keywords:
            last = (t.text, k)
    if last is None:
        return None
    return (last[0], last[1], tk.text(s, last[1] - 1) if last[1] > s else None)


def _params(tk, lang, rng):
    a, b = rng
    if b <= a:
        return []
    items = _split_args(tk, a, b)
    if items is None:
        return []
    out = []
    for s, e in items:
        got = _param_item(tk, lang, s, e)
        if got is not None:
            out.append(got)
    return out


def _keyword_decl(tk, lang, info, s, scope):
    sig = tk.sig
    n = len(sig)
    j = s + 1
    if j >= n:
        return None
    if sig[j].kind == 'name' and sig[j].text in lang.function_keywords:
        return None
    found = False
    while j < n:
        if sig[j].kind != 'name' or sig[j].text in lang.keywords:
            break
        name_idx = j
        j += 1
        typ = None
        if lang.decl_attributes and _is(tk, j, '<'):
            e = j + 1
            while e < n and e - j <= 3 and not _is(tk, e, '>'):
                e += 1
            if e < n and _is(tk, e, '>'):
                j = e + 1
        if lang.decl_colon_types and _is(tk, j, ':'):
            e = j + 1
            depth = 0
            while e < n:
                x = sig[e]
                if x.kind == 'punct':
                    if x.text in OPEN:
                        depth += 1
                    elif x.text in CLOSE:
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0 and x.text in ('=', ',', ';'):
                        break
                e += 1
            typ = tk.text(j + 1, e - 1) if e > j + 1 else None
            j = e
        info._decl(sig[name_idx].text, name_idx, _type_name(typ) if typ else None, scope)
        found = True
        if _is(tk, j, ','):
            j += 1
            continue
        break
    if not found:
        return None
    if _is(tk, j, '='):
        info.decl_eq.add(j)
    return j


def _for_vars(tk, lang, info, loop):
    sig = tk.sig
    j = loop['start'] + 1
    end = loop['header_end']
    depth = 0
    scope = info.owner[loop['start']]
    while j < end:
        t = sig[j]
        if t.kind == 'punct':
            if t.text in OPEN:
                depth += 1
            elif t.text in CLOSE:
                depth -= 1
            elif depth == 0 and t.text == '=':
                info.decl_eq.add(j)
                return
        elif t.kind == 'name' and depth == 0:
            if t.text in lang.keywords:
                if t.text in lang.for_in_words:
                    return
            else:
                info._decl(t.text, j, None, scope)
        j += 1


def _chain_root(tk, lang, k):
    """(name, index) of the leftmost name of the postfix chain ending at token k."""
    sig = tk.sig
    depth = 0
    j = k
    while j >= 0:
        t = sig[j]
        if t.kind == 'punct':
            if t.text in CLOSE:
                depth += 1
            elif t.text in OPEN:
                if depth == 0:
                    return None
                depth -= 1
            elif depth == 0 and t.text not in lang.qualifiers and t.text not in ('*', '&', '!', '?'):
                return None
        elif t.kind == 'name':
            if depth == 0:
                if j >= 1 and sig[j - 1].kind == 'punct' and sig[j - 1].text in lang.qualifiers:
                    j -= 1
                    continue
                if t.text in lang.keywords:
                    return None
                return (t.text, j)
        elif depth == 0:
            return None
        j -= 1
    return None


def _target_start(tk, lang, p):
    sig = tk.sig
    j = p
    while j >= 0:
        t = sig[j]
        if t.kind == 'punct' and t.text in CLOSE:
            o = tk.open_of.get(j)
            if o is None:
                return None
            j = o - 1
        elif t.kind == 'name' and t.text not in lang.keywords:
            break
        else:
            return None
    if j < 0 or sig[j].kind != 'name':
        return None
    start = j
    while (start >= 2 and sig[start - 1].kind == 'punct' and sig[start - 1].text in lang.qualifiers
           and sig[start - 2].kind == 'name' and sig[start - 2].text not in lang.keywords):
        start -= 2
    return start


def _assign_roots(tk, lang, i):
    """(name, index, member) targets written by the assignment operator at i."""
    sig = tk.sig
    p = i - 1
    if p < 0:
        return []
    ends = []
    if lang.multi_assign:
        while p >= 0:
            t = sig[p]
            if not (t.kind == 'name' or (t.kind == 'punct' and t.text in (')', ']', '}'))):
                break
            start = _target_start(tk, lang, p)
            if start is None:
                break
            ends.append(p)
            before = start - 1
            if before >= 0 and _is(tk, before, ','):
                p = before - 1
                continue
            break
    else:
        t = sig[p]
        if t.kind == 'name' or (t.kind == 'punct' and t.text in (')', ']', '}')):
            ends.append(p)
    out = []
    for end in ends:
        root = _chain_root(tk, lang, end)
        if root is None:
            continue
        name, idx = root
        start = _target_start(tk, lang, end)
        simple = start is not None and start == idx and end == idx
        if simple:
            out.append((name, idx, False))
        elif lang.member_write_unstable:
            out.append((name, idx, True))
    return out


def _unary(tk, lang, i):
    if i == 0:
        return True
    p = tk.sig[i - 1]
    if p.kind == 'name':
        return p.text in lang.keywords
    if p.kind == 'punct':
        return p.text not in (')', ']', '}', ')')
    return False


def _stmt_start(tk, lang, i):
    """True when token i can begin a statement."""
    if i <= 0:
        return True
    sig = tk.sig
    p = sig[i - 1]
    gap = tk.src[p.end:sig[i].start]
    if p.kind == 'punct':
        if p.text == ';':
            return True
        if (lang.label_style == 'double_colon' and p.text == '::' and i >= 3
                and sig[i - 2].kind == 'name' and _is(tk, i - 3, '::')):
            return True
        if lang.label_style == 'colon' and p.text == ':' and i >= 2 and sig[i - 2].kind == 'name':
            if sig[i - 2].text not in ('case', 'default', 'public', 'private', 'protected'):
                return True
        if lang.asi and (p.text in (')', ']', '}', '++', '--')
                        or p.text in lang.statement_boundary_punct):
            return '\n' in gap
        return False
    if p.kind == 'name':
        if p.text in lang.statement_boundary_words:
            return True
        if p.text in lang.literal_keywords:
            return lang.asi and '\n' in gap
        if p.text in lang.keywords:
            return False
        return lang.asi and '\n' in gap
    if lang.asi:
        return '\n' in gap
    return False


def _risky(tk, lang, param_openers=frozenset()):
    """Occurrences of names as call arguments or as receivers of method calls."""
    sig = tk.sig
    out = {}
    stack = []
    for i, t in enumerate(sig):
        if t.kind == 'punct':
            if t.text == '(':
                p = i - 1
                is_call = p >= 0 and ((sig[p].kind == 'name' and sig[p].text not in lang.keywords
                                       and sig[p].text not in lang.control)
                                      or _is(tk, p, ')', ']'))
                if (not is_call and lang.bang_calls and p >= 1 and _is(tk, p, '!')
                        and sig[p - 1].kind == 'name'):
                    is_call = True
                if i in param_openers:
                    is_call = False
                stack.append(is_call)
            elif t.text == ')' and stack:
                stack.pop()
        elif t.kind == 'name':
            if any(stack):
                out.setdefault(t.text, []).append(i)
            elif (any(_is(tk, i + 1, op) for op in lang.qualifiers)
                  and _name(tk, i + 2) and _is(tk, i + 3, '(')):
                out.setdefault(t.text, []).append(i)
    return out


class _Info:
    def __init__(self, tk, lang):
        self.tk = tk
        self.lang = lang
        self.blocks, self.kind_at = _parse_blocks(tk, lang)
        by_start = {b['start']: b for b in self.blocks}
        self.functions = _functions(tk, lang, by_start)
        self.loops = _loops(self.blocks)
        self.owner = owners(tk, self.functions)
        sig = tk.sig
        self.function_names = {f['full_name'] or f['name'] for f in self.functions if f['name']}
        self.type_names = {sig[i + 1].text for i, t in enumerate(sig[:-1])
                           if t.kind == 'name' and t.text in lang.type_keywords and sig[i + 1].kind == 'name'}
        self.decls = {}
        self.decl_eq = set()
        self.writes = {}
        param_openers = {f['params'][0] - 1 for f in self.functions if f['params'][1] > f['params'][0]}
        self.risky = _risky(tk, lang, param_openers) if lang.mutation_via_call else {}
        if lang.risky_hook is not None:
            lang.risky_hook(tk, self, self.risky)
        self.brace_depth = [0] * len(sig)
        if lang.brace_is_table:
            depth = 0
            for i, t in enumerate(sig):
                if t.kind == 'punct' and t.text == '}':
                    depth -= 1
                self.brace_depth[i] = depth
                if t.kind == 'punct' and t.text == '{':
                    depth += 1
        self._declarations()
        self._writes_scan()

    def _decl(self, name, idx, typ, scope=None):
        self.decls.setdefault(name, []).append((idx, typ, scope))

    def decl_type(self, name):
        entries = self.decls.get(name)
        return entries[0][1] if entries and len(entries) == 1 else None

    def stable_names(self, start, loop_owner=None):
        out = set()
        for name, entries in self.decls.items():
            if len(entries) != 1 or self.writes.get(name):
                continue
            idx, typ, scope = entries[0]
            if idx >= start:
                continue
            if self.lang.stable_lexical and scope is not None:
                a, b = scope['body']
                if not (a <= start < b):
                    continue
                func = scope.get('func', scope) if isinstance(scope, dict) else scope
                if loop_owner is not func:
                    continue
            out.add(name)
        return out

    def risky_outside(self, names, s, e):
        return any(k < s or k > e for name in names for k in self.risky.get(name, ()))

    def _declarations(self):
        tk = self.tk
        lang = self.lang
        sig = tk.sig
        for f in self.functions:
            for name, idx, typ in _params(tk, lang, f['params']):
                self._decl(name, idx, _type_name(typ) if typ else None, f)
        for i, t in enumerate(sig):
            if t.kind == 'name' and t.text in lang.decl_keywords:
                _keyword_decl(tk, lang, self, i, self.owner[i])
        for lp in self.loops:
            if lp['keyword'] in lang.for_keywords:
                _for_vars(tk, lang, self, lp)
        if lang.implicit_locals:
            buckets = {id(f): {name for name, _, _ in _params(tk, lang, f['params'])}
                       for f in self.functions}
            for i, t in enumerate(sig):
                if t.kind != 'punct' or i in self.decl_eq:
                    continue
                if t.text not in lang.assign_ops and t.text not in lang.super_assign:
                    continue
                if lang.brace_is_table and self.brace_depth[i] > 0:
                    continue
                owner = self.owner[i]
                if owner is None:
                    continue
                for name, idx, member in _assign_roots(tk, lang, i):
                    if member or name in buckets.setdefault(id(owner), set()) or name in self.decls \
                            or t.text in lang.super_assign:
                        continue
                    if lang.local_name_ok is not None and not lang.local_name_ok(name):
                        continue
                    self._decl(name, idx, None, owner)
                    self.decl_eq.add(i)
                    buckets[id(owner)].add(name)
        if lang.decl_hook is not None:
            lang.decl_hook(tk, self, lang)

    def _writes_scan(self):
        tk = self.tk
        lang = self.lang
        sig = tk.sig
        n = len(sig)
        for i, t in enumerate(sig):
            if t.kind != 'punct':
                continue
            if t.text in lang.assign_ops or t.text in lang.super_assign:
                if i in self.decl_eq:
                    continue
                if lang.brace_is_table and self.brace_depth[i] > 0:
                    continue
                for name, idx, member in _assign_roots(tk, lang, i):
                    self.writes[name] = self.writes.get(name, 0) + 1
            elif t.text in lang.incdec:
                for q in (i - 1, i + 1):
                    if 0 <= q < n and sig[q].kind == 'name':
                        if q >= 1 and sig[q - 1].kind == 'punct' and sig[q - 1].text in lang.qualifiers:
                            if lang.member_write_unstable:
                                root = _chain_root(tk, lang, q)
                                if root is not None:
                                    self.writes[root[0]] = self.writes.get(root[0], 0) + 1
                        elif sig[q].text not in lang.keywords:
                            self.writes[sig[q].text] = self.writes.get(sig[q].text, 0) + 1
            elif lang.address_of and t.text == '&' and (lang.address_of == 'always' or _unary(tk, lang, i)):
                if i + 1 < n and sig[i + 1].kind == 'name' and sig[i + 1].text not in lang.keywords:
                    self.writes[sig[i + 1].text] = self.writes.get(sig[i + 1].text, 0) + 1


# ---- rules -----------------------------------------------------------------

def _in_ghost_declaration(tk, lang, k):
    """True when the call at k initialises a declaration that GHOST itself wrote."""
    stem = lang.alias.split('{', 1)[0]
    if not stem:
        return False
    sig = tk.sig
    src = tk.src
    for j in range(k - 1, max(-1, k - 14), -1):
        t = sig[j]
        nxt = sig[j + 1]
        if '\n' in src[t.end:nxt.start]:
            if not (t.kind == 'punct' and t.text not in CLOSE and t.text != ';'):
                return False
        if t.kind == 'punct' and t.text in (';', '{', '}'):
            return False
        if t.kind == 'name':
            if t.text in lang.keywords:
                return False
            if stem in t.text:
                return True
    return False


def _match_construct(tk, lang, info, i):
    sig = tk.sig
    for rule in lang.constructs:
        for form in rule.forms:
            recv = None
            toks = form
            if form[0] is None:
                k = i - 1
                if k < 0 or sig[k].kind != 'name' or (k >= 1 and sig[k - 1].kind == 'punct'
                                                      and sig[k - 1].text in lang.qualifiers):
                    continue
                if rule.receiver_type is not None and info.decl_type(sig[k].text) != rule.receiver_type:
                    continue
                recv = k
                toks = form[1:]
            elif (not lang.allow_qualified_construct and i >= 1 and sig[i - 1].kind == 'punct'
                  and sig[i - 1].text in lang.qualifiers):
                continue
            if not _matches(tk, i, toks):
                continue
            opener = i + len(toks)
            if not _is(tk, opener, '('):
                continue
            close = tk.closer(opener)
            tail_end = close
            if rule.tail:
                if not _matches(tk, close + 1, rule.tail):
                    continue
                tail_end = close + len(rule.tail)
                if rule.tail_paren:
                    if not _is(tk, tail_end + 1, '('):
                        continue
                    tail_end = tk.closer(tail_end + 1)
            args = _split_args(tk, opener + 1, close)
            if not args or rule.arg >= len(args):
                continue
            if rule.arg_counts is not None and len(args) not in rule.arg_counts:
                continue
            s, e = args[rule.arg]
            if rule.arg_label:
                if e - s < 3 or not _is(tk, s + 1, ':'):
                    continue
                s += 2
            if e - s != 1 or sig[s].kind != 'string':
                continue
            if lang.plain_literal is not None and not lang.plain_literal(sig[s]):
                continue
            if rule.skip_plain_single:
                text = sig[s].text
                inner = text[1:-1] if len(text) >= 2 and text[0] in '"\'' and text[-1] == text[0] else text
                if len(inner) == 1 and inner not in '.$|()[{^?*+\\':
                    continue
            if rule.all_literal:
                if not all(e2 - s2 == 1 and sig[s2].kind in ('string', 'number', 'char')
                           for s2, e2 in args):
                    continue
            if recv is not None:
                span_start = recv
            else:
                span_start = i
                while (span_start >= 2 and sig[span_start - 1].kind == 'punct'
                       and sig[span_start - 1].text in lang.qualifiers
                       and sig[span_start - 2].kind == 'name'):
                    span_start -= 2
            if _in_ghost_declaration(tk, lang, span_start):
                continue
            span_end = tail_end
            kind = 'rx' if rule.family == 'regex' else 'obj'
            alias = lang.alias.format(kind=kind, KIND=kind.upper(), line=sig[span_start].line,
                                      col=tk.col(span_start))
            if alias in tk.src:
                continue
            fields = {'alias': alias, 'recv': tk.text(recv, recv) if recv is not None else '',
                      'callee': tk.text(span_start, opener - 1),
                      'tail': tk.text(close + 1, tail_end) if rule.tail else '',
                      'args': tk.src[sig[opener].end:sig[close].start]}
            for n, (s2, e2) in enumerate(args):
                fields['arg%d' % n] = tk.text(s2, e2 - 1) if e2 > s2 else ''
            return (span_start, span_end, alias, rule, rule.usage.format(**fields), fields)
    return None


def _construct_sites(tk, lang, info):
    if not lang.constructs:
        return []
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for f in info.functions:
        a, b = f['body']
        calls = []
        i = a
        while i < b:
            hit = _match_construct(tk, lang, info, i) if info.owner[i] is f else None
            if hit is not None and lang.construct_guard is not None \
                    and not lang.construct_guard(tk, info, hit[0]):
                hit = None
            if hit is None:
                i += 1
                continue
            calls.append(hit)
            i = hit[1] + 1
        if not calls or len(calls) > 10:
            continue
        local = info.owner[f['start']] is not None
        member = info.kind_at[f['start']] == 'type'
        lines = []
        for _, _, alias, rule, _, fields in calls:
            template = rule.decl
            if rule.scope != 'function':
                template = rule.local_decl if local else (rule.decl if member else rule.decl_top)
            if template is None:
                lines = None
                break
            lines.append(template.format(**fields))
        if lines is None:
            continue
        edits = [(sig[s].start, sig[e].end, usage) for s, e, _, _, usage, _ in calls]
        if all(call[3].scope == 'function' for call in calls):
            at = sig[f['body_open']].end
            if src[at:at + 1] == '\n':
                at += 1
            first = f['body'][0]
            if first < len(sig) and tk.at_line_start(sig[first].start):
                indent = tk.indent(first)
            else:
                indent = tk.indent(f['start']) + '    '
            edits.append((at, at, ''.join(indent + line + eol for line in lines)))
        else:
            at = insert_offset(tk, f['start'])
            edits.append((at, at, ''.join(line + eol + eol for line in lines)))

        def build(subset):
            return _rewrite(src, lang, [(sig[s].start, sig[e].end, usage)
                                        for s, e, _, _, usage, _ in subset] + [edits[-1]])

        variants = {}
        whole = build(calls)
        if whole is not None:
            variants[calls[0][3].prefix + '_all'] = whole
        if 1 < len(calls) <= 4:
            for call in calls:
                one = build([call])
                if one is not None:
                    variants['%s_%d_%d' % (call[3].prefix, sig[call[0]].line, tk.col(call[0]))] = one
        if variants:
            out.append(Site(f['name'], sig[calls[0][0]].line, calls[0][3].family,
                            calls[0][3].reason, variants))
    return out


def _pure_method(tk, lang, i, stable):
    pure = lang.pure
    if pure is None or not pure.methods:
        return None
    sig = tk.sig
    if (_name(tk, i) not in pure.methods
            or not any(_is(tk, i - 1, op) for op in lang.call_quals)):
        return None
    if _is(tk, i + 1, '('):
        if not _is(tk, i + 2, ')'):
            return None
        end = i + 2
    elif lang.bare_pure_methods:
        if i + 1 < len(sig):
            nxt = sig[i + 1]
            if not _has_break(tk.src, sig[i].end, nxt.start, lang.line_continuation):
                if nxt.kind in ('name', 'number', 'string', 'char', 'regex'):
                    if nxt.text not in (lang.statement_boundary_words
                                        | {'if', 'unless', 'while', 'until', 'rescue', 'and', 'or', 'not',
                                           'in', 'then', 'else', 'elsif', 'when', 'do', 'end'}):
                        return None
                elif nxt.kind == 'punct' and (nxt.text in lang.assign_ops or nxt.text in lang.super_assign):
                    return None
        end = i
    else:
        return None
    k = i - 2
    if k < 0 or sig[k].kind != 'name' or (k >= 1 and sig[k - 1].kind == 'punct'
                                          and sig[k - 1].text in lang.qualifiers):
        return None
    if sig[k].text in lang.keywords or sig[k].text not in stable:
        return None
    return (k, end, (sig[k].text,), None)


def _pure_function(tk, lang, info, i, stable):
    pure = lang.pure
    if pure is None or not pure.functions:
        return None
    sig = tk.sig
    t = sig[i]
    if i >= 1 and sig[i - 1].kind == 'punct' and sig[i - 1].text in lang.qualifiers:
        return None
    for entry in pure.functions:
        pkg, fname, lo, hi = entry[:4]
        decl = entry[4] if len(entry) > 4 else None
        if pkg is None:
            if t.text != fname or not _is(tk, i + 1, '('):
                continue
            opener = i + 1
            full = fname
        else:
            if not any(_is(tk, i + 1, op) for op in lang.call_quals):
                continue
            if _name(tk, i + 2) != fname or not _is(tk, i + 3, '('):
                continue
            opener = i + 3
            full = pkg + '.' + fname
        head = pkg if pkg is not None else fname
        if head in info.decls or info.writes.get(head):
            continue
        if head in info.function_names or full in info.function_names:
            continue
        if pkg is not None and pkg in info.type_names:
            continue
        if full in info.decls or info.writes.get(full):
            continue
        close = tk.closer(opener)
        args = _split_args(tk, opener + 1, close)
        if args is None or len(args) < lo or (hi is not None and len(args) > hi):
            continue
        names = []
        ok = True
        for s, e in args:
            if e - s != 1:
                ok = False
                break
            x = sig[s]
            if x.kind in ('string', 'number', 'char'):
                continue
            if x.kind != 'name' or x.text not in stable:
                ok = False
                break
            names.append(x.text)
        if ok:
            return (i, close, tuple(names), decl)
    return None


def _first_call(tk, lang, info, lp):
    a, b = lp['body']
    loop_owner = info.owner[lp['start']]
    stable = info.stable_names(lp['start'], loop_owner)
    if not stable:
        return None
    for i in range(a, b):
        if tk.sig[i].kind != 'name':
            continue
        if lang.invariant_owner_match and info.owner[i] is not loop_owner:
            continue
        got = _pure_method(tk, lang, i, stable) or _pure_function(tk, lang, info, i, stable)
        if got is None:
            continue
        if lang.mutation_via_call and info.risky_outside(got[2], got[0], got[1]):
            continue
        return got
    return None


def _invariant_sites(tk, lang, info):
    if lang.pure is None:
        return []
    sig = tk.sig
    src = tk.src
    eol = eol_of(src)
    out = []
    for lp in info.loops:
        i = lp['start']
        start = i
        if not _stmt_start(tk, lang, i):
            continue
        if not tk.at_line_start(sig[start].start):
            continue
        call = _first_call(tk, lang, info, lp)
        if call is None:
            continue
        line = sig[start].line
        alias = '_ghost_invariant_%d' % line
        if alias in src:
            continue
        a, b = call[0], call[1]
        decl = call[3] or lang.inv_decl
        at = tk.line_start(sig[start].start)
        edits = [(sig[a].start, sig[b].end, alias),
                 (at, at, tk.indent(start) + decl.format(
                     alias=alias, expr=src[sig[a].start:sig[b].end]) + eol)]
        new = _rewrite(src, lang, edits)
        if new is not None:
            fn = info.owner[i]
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant', lang.reason_invariant,
                            {'invariant_%d' % line: new}))
    return out


def _rewrite(src, lang, edits):
    new = rewrite(src, lang.spec, edits)
    if new is None:
        return None
    try:
        tk = Tokens(new, Lexer(lang.spec).lex(new))
        _parse_blocks(tk, lang)
    except (LexError, StructureError):
        return None
    return new


def make(lang, prepare=None, extra=None):
    """Build a language pack module from its end-keyword configuration.

    prepare(src) may return a per-file configuration. extra(tk, info, cfg) may
    return additional sites that the two built-in rules do not cover.
    """
    def discover(src, path=''):
        cfg = prepare(src) if prepare is not None else lang
        tk = Tokens(src, Lexer(cfg.spec).lex(src))
        info = _Info(tk, cfg)
        sites = _construct_sites(tk, cfg, info) + _invariant_sites(tk, cfg, info)
        if extra is not None:
            sites = sites + list(extra(tk, info, cfg))
        return sorted(sites, key=lambda s: s.line)

    families = tuple(dict.fromkeys([c.family for c in lang.constructs] +
                                   (['invariant'] if lang.pure else [])))
    return SimpleNamespace(LANGUAGE=lang.code, NAME=lang.name, EXTENSIONS=lang.extensions,
                           SKIP_DIRS=lang.skip_dirs, FAMILIES=families, SPEC=lang.spec,
                           CONFIG=lang, discover=discover)
