"""Brace-language engine: one configuration per language, two narrow checks.

construct: a stateless object built from literal arguments inside a function.
invariant: a pure call on a name that nothing in the file changes.

Both checks are syntactic. A suggestion is a hypothesis for a workload the
scanner has never run, so every site stays needs_workload.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from types import SimpleNamespace

from .core import (CLOSE, OPEN, LexError, Lexer, Site, Spec, Tokens, eol_of, insert_offset,
                   is_punct as _is, name_at as _name, owners, rewrite, split_args as _split_args)

C_OPERATORS = ('>>>=', '<<=', '>>=', '...', '===', '!==', '>>>', '==', '!=', '<=', '>=', '&&', '||',
               '??', '?.', '=>', '->', '::', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=',
               '^=', '<<', '>>')
_QUALIFIERS = ('.', '::', '->', '?.')
_TYPE_PUNCT = ('.', '::', '?', '*', '&', '!', '**', '...')
_TYPE_MODIFIERS = frozenset({'final', 'const', 'volatile', 'static', 'unsigned', 'signed', 'mutable',
                             'readonly', 'ref', 'out', 'in', 'params', 'public', 'private', 'protected',
                             'internal', 'extern', 'register', 'auto', 'thread_local', 'constexpr',
                             'explicit', 'inline', 'virtual', 'override', 'sealed', 'abstract',
                             'required', 'lateinit', 'memory', 'storage', 'calldata', 'var'})


@dataclass(frozen=True)
class Construct:
    """A stateless object built from literal arguments, safe to build once."""
    family: str
    prefix: str
    forms: tuple                 # token texts that start the call; a leading None means a typed receiver
    decl: str                    # declaration inside a type body; {alias}, {args}, {argN}, {callee}
    reason: str
    decl_top: str | None = None  # declaration at file or namespace scope
    local_decl: str | None = None  # declaration inside another function
    scope: str = 'member'        # member | function (a static at the top of the function body)
    arg: int = 0                 # index of the argument that must be one string literal
    arg_counts: tuple | None = None
    all_literal: bool = False
    receiver_type: str | None = None
    arg_label: bool = False
    tail: tuple = ()
    tail_paren: bool = False      # the fixed tail is followed by a parenthesised group that belongs to the call
    after: tuple = ()              # tokens that must follow the call without belonging to it; None stands for any name
    after_paren: bool = False      # ... and a parenthesised group must follow them
    usage: str = '{alias}'
    skip_plain_single: bool = False  # String.split avoids the regex engine for one plain character


@dataclass(frozen=True)
class Pure:
    """Calls that only read their arguments."""
    methods: frozenset = frozenset()   # receiver.method() without arguments
    functions: tuple = ()              # (qualifier or None, name, min args, max args)


@dataclass(frozen=True)
class Lang:
    code: str
    name: str
    extensions: tuple
    spec: Spec
    keywords: frozenset               # reserved words only; contextual keywords stay identifiers
    skip_dirs: tuple = ()
    control: frozenset = frozenset({'if', 'for', 'while', 'switch', 'catch', 'foreach', 'using', 'lock',
                                    'fixed', 'synchronized', 'with'})
    function_keywords: tuple = ()
    keyword_no_parens: bool = False
    method_style: bool = False
    typed_functions: bool = False   # definitions written as `type name(params) { body }` or `name(params) { body }`
    header_keywords: frozenset = frozenset()   # statements that must stay at the top of a file, such as package and import
    generics_after_name: bool = False
    allow_eq_before_body: bool = False
    brace_same_line: bool = False    # the body brace must be on the line of the header, so an expression body is not a function
    typed_need_type: bool = False    # a typed definition needs a type or modifier before the name, never a bare statement
    loop_keywords: tuple = ('for', 'while')
    do_keyword: str | None = 'do'
    foreach: tuple = ()
    loop_skip_decl: frozenset = frozenset()   # a loop header may declare its variable: `foreach my $x (...)`
    block_loops: tuple = ()
    loop_parens: bool = True
    for_in: bool = False
    asi: bool = False
    decl_keywords: tuple = ()
    typed_decls: bool = False
    param_style: str = 'type_first'   # type_first | name_colon | sigil | plain
    implicit_locals: bool = False
    super_assign: tuple = ()
    sigil: str = ''
    assign_ops: frozenset = frozenset({'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=',
                                       '>>=', '>>>='})
    incdec: frozenset = frozenset({'++', '--'})
    address_of: bool | str = False    # True: unary & only; 'always': any & before a name
    member_write_unstable: bool = False
    mutation_via_call: bool = False
    bang_calls: bool = False         # name!( ... ) is a call too, so its arguments may be mutated
    modifiers: frozenset = frozenset({'public', 'private', 'protected', 'static', 'final', 'abstract',
                                      'synchronized', 'native', 'transient', 'volatile', 'strictfp',
                                      'sealed', 'const', 'mutable', 'lateinit', 'inline', 'explicit',
                                      'friend', 'constexpr', 'thread_local', 'register', 'signed',
                                      'unsigned', 'extern', 'virtual', 'override', 'readonly',
                                      'required', 'internal', 'open', 'unsafe', 'ref', 'out', 'in',
                                      'params', 'this', 'partial', 'async', 'new', 'auto', 'default',
                                      'memory', 'storage', 'calldata'})
    type_words: frozenset = frozenset()
    no_field_types: frozenset = frozenset()   # type bodies that take no member field, such as an interface
    type_keywords: frozenset = frozenset({'class', 'struct', 'interface', 'enum', 'object', 'trait',
                                          'impl', 'record', 'contract', 'extension', 'union',
                                          'protocol'})
    constructs: tuple = ()
    pure: Pure | None = None
    inv_decl: str = 'const {alias} = {expr};'
    alias: str = '_ghost_{kind}_{line}_{col}'
    reason_invariant: str = ('Candidate invariant. Check empty iterables, null values, exceptions, type, '
                             'mutation and side effects before hoisting.')


# ---- literal forms ---------------------------------------------------------

def triple_quoted(quote):
    """Text blocks: the same quote three times, spanning lines."""
    marker = quote * 3

    def read(src, i):
        if not src.startswith(marker, i):
            return None
        end = src.find(marker, i + 3)
        if end < 0:
            raise LexError('unterminated text block')
        return end + 3, 'string'
    return read


def prefixed(prefixes):
    """C and C++ string prefixes such as u8, u, U and L."""
    def read(src, i):
        for p in prefixes:
            if src.startswith(p, i) and i + len(p) < len(src) and src[i + len(p)] in '"\'':
                j = i + len(p)
                quote = src[j]
                if src.startswith(quote * 3, j):
                    return triple_quoted(quote)(src, j)
                return Lexer._string_end(src, j, quote, 0), 'string'
        return None
    return read


def raw_cpp(src, i):
    """R"delimiter( ... )delimiter" with an optional u8, u, U or L prefix."""
    j = i
    for p in ('u8', 'u', 'U', 'L'):
        if src.startswith(p, i):
            j = i + len(p)
            break
    if not src.startswith('R"', j):
        return None
    paren = src.find('(', j + 2)
    if paren < 0 or paren - (j + 2) > 16 or '\n' in src[j + 2:paren]:
        return None
    delim = src[j + 2:paren]
    end = src.find(')' + delim + '"', paren)
    if end < 0:
        raise LexError('unterminated raw string')
    return end + len(delim) + 2, 'string'


def raw_rust(src, i):
    """r"text", r#"text"# and their byte-string forms."""
    j = i + 1 if src.startswith('b', i) and src[i + 1:i + 2] in ('r', '"', "'") else i
    if not src.startswith('r', j):
        return None
    k = j + 1
    hashes = 0
    while k < len(src) and src[k] == '#':
        hashes += 1
        k += 1
    if k >= len(src) or src[k] != '"':
        return None
    end = src.find('"' + '#' * hashes, k + 1)
    if end < 0:
        raise LexError('unterminated raw string')
    return end + 1 + hashes, 'string'


def verbatim(src, i):
    """C# @"text" where a doubled quote is one quote."""
    if not src.startswith('@"', i):
        return None
    j = i + 2
    n = len(src)
    while j < n:
        if src[j] == '"':
            if src[j + 1:j + 2] == '"':
                j += 2
                continue
            return j + 1, 'string'
        j += 1
    raise LexError('unterminated verbatim string')


def _interpolation(src, j):
    depth = 1
    n = len(src)
    while j < n:
        c = src[j]
        if c == '"':
            j = verbatim(src, j)[0] if src.startswith('@"', j) else Lexer._string_end(src, j, '"', 0)
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return -1


def interpolated(src, i):
    """C# $"text {expr} text" and its verbatim forms."""
    if src[i] != '$' and not src.startswith('@$', i):
        return None
    j = i + 1
    raw = False
    if src.startswith('@"', j):
        j += 2
        raw = True
    elif src.startswith('"', j):
        j += 1
    elif src.startswith('@$"', i):
        j = i + 3
        raw = True
    else:
        return None
    n = len(src)
    while j < n:
        c = src[j]
        if c == '\\' and not raw:
            j += 2
            continue
        if c == '"':
            if raw and src[j + 1:j + 2] == '"':
                j += 2
                continue
            return j + 1, 'string'
        if c == '{':
            if src[j + 1:j + 2] == '{':
                j += 2
                continue
            j = _interpolation(src, j + 1)
            if j < 0:
                raise LexError('unterminated interpolation')
            continue
        if c == '\n' and not raw:
            raise LexError('unterminated interpolated string')
        j += 1
    raise LexError('unterminated interpolated string')


# ---- structure -------------------------------------------------------------

def _matches(tk, i, toks):
    sig = tk.sig
    if i + len(toks) > len(sig):
        return False
    return all(sig[i + k].text == t for k, t in enumerate(toks))


def _skip_angles(tk, j):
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
        elif depth > 0 and x in (';', '{', '}', '(', ')'):
            return None
    return None


def _brace_after(tk, j, allow_eq=False, same_line=False):
    """First brace that opens a body after a parameter list; None at ';', '=' or a closer."""
    sig = tk.sig
    depth = 0
    for i in range(j, len(sig)):
        t = sig[i]
        if same_line and i > 0 and depth == 0 and '\n' in tk.src[sig[i - 1].end:t.start]:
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
                return i
            depth += 1
        elif x == '}':
            if depth == 0:
                return None
            depth -= 1
        elif depth == 0 and x == ';':
            return None
        elif depth == 0 and x == '=' and not allow_eq:
            return None
    return None


def _type_word(sig, i, lang):
    """The type keyword whose body the brace at i opens, or None for a plain block."""
    depth = 0
    for k in range(i - 1, max(-1, i - 300), -1):
        t = sig[k]
        if t.kind == 'punct':
            x = t.text
            if x == '}':
                if depth == 0:
                    return None
                depth += 1
            elif x in CLOSE:
                depth += 1
            elif x in OPEN:
                if depth == 0:
                    return None
                depth -= 1
            elif depth == 0:
                if x == ';':
                    return None
                if x == ':' and k >= 1 and sig[k - 1].kind == 'name' and sig[k - 1].text in (
                        'public', 'private', 'protected', 'internal', 'case', 'default'):
                    return None
        elif t.kind == 'name' and depth == 0 and t.text in lang.type_keywords:
            return t.text
    return None


def _type_header(sig, i, lang):
    """True when the brace at i opens a type body rather than a plain block."""
    return _type_word(sig, i, lang) is not None


def _enclosing_type_open(tk, k):
    """Index of the brace that opens the innermost body around token k."""
    sig = tk.sig
    depth = 0
    for i in range(k, -1, -1):
        t = sig[i]
        if t.kind != 'punct':
            continue
        if t.text == '}':
            depth += 1
        elif t.text == '{':
            if depth == 0:
                return i
            depth -= 1
    return 0


def _chain_root(tk, lang, k):
    """Leftmost name of the postfix chain that ends at token k."""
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
            elif depth == 0 and t.text not in _QUALIFIERS + ('*', '&', '!', '?'):
                return None
        elif t.kind == 'name':
            if depth == 0:
                if j >= 1 and _is(tk, j - 1, *_QUALIFIERS + ('!', '?')):
                    j -= 1
                    continue
                return None if t.text in lang.keywords else t.text
        elif depth == 0:
            return None
        j -= 1
    return None


def _assign_root(tk, lang, i):
    """(name, index) written by the assignment at i, or None."""
    sig = tk.sig
    p = i - 1
    if p < 0:
        return None
    t = sig[p]
    if t.kind == 'name':
        if t.text in lang.keywords:
            return None
        if p >= 1 and _is(tk, p - 1, *_QUALIFIERS):
            if not lang.member_write_unstable:
                return None
            root = _chain_root(tk, lang, p)
            return None if root is None else (root, p)
        if p >= 2 and _is(tk, p - 1, ':') and lang.sigil and sig[p - 2].text.startswith(lang.sigil):
            return None
        return (t.text, p)
    if t.kind == 'punct' and t.text in (']', ')', '}') and lang.member_write_unstable:
        root = _chain_root(tk, lang, p)
        return None if root is None else (root, p)
    return None


def _unary(tk, lang, i):
    if i == 0:
        return True
    p = tk.sig[i - 1]
    if p.kind == 'name':
        return p.text in lang.keywords
    if p.kind == 'punct':
        return p.text not in (')', ']', '}')
    return False


def _stmt_start(tk, i, lang):
    """True when token i can begin a statement: after a boundary, or a line break that ends one."""
    if i <= 0:
        return True
    sig = tk.sig
    p = sig[i - 1]
    if p.kind == 'punct':
        if p.text in (';', '{', '}'):
            return True
        if p.text == ':':
            return i >= 2 and sig[i - 2].kind == 'name' and sig[i - 2].text in (
                'public', 'private', 'protected', 'internal', 'case', 'default')
        if not lang.asi or p.text not in (')', ']', '++', '--'):
            return False
    elif p.kind == 'name':
        if p.text in lang.keywords or not lang.asi:
            return False
    elif p.kind not in ('number', 'string', 'char') or not lang.asi:
        return False
    return '\n' in tk.src[p.end:sig[i].start]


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


def _member_start(tk, k):
    """First token of the declaration that contains token k."""
    sig = tk.sig
    depth = 0
    for i in range(k - 1, -1, -1):
        t = sig[i]
        if t.kind != 'punct':
            continue
        x = t.text
        if x in CLOSE:
            if depth == 0 and x == '}':
                return i + 1
            depth += 1
        elif x in OPEN:
            if depth == 0:
                if x == '{':
                    return i + 1
                continue
            depth -= 1
        elif depth == 0 and x == ';':
            return i + 1
    return 0


def _header_end(tk, lang, s):
    """First token after the package and import statements that open a file."""
    sig = tk.sig
    n = len(sig)
    i = s
    while i < n and sig[i].kind == 'name' and sig[i].text in lang.header_keywords:
        j = i + 1
        while j < n:
            if sig[j].kind == 'punct' and sig[j].text == ';':
                j += 1
                break
            prev = sig[j - 1]
            if '\n' in tk.src[prev.end:sig[j].start] and (prev.kind in ('name', 'string', 'number')
                                                         or (prev.kind == 'punct' and prev.text in (')', ']', '*'))):
                break
            j += 1
        i = j
    return i


def _binding(tk, lang, i):
    sig = tk.sig
    k = i - 1
    if k >= 1 and _is(tk, k, '=', ':', '<-') and sig[k - 1].kind == 'name' \
            and sig[k - 1].text not in lang.keywords:
        return sig[k - 1].text
    return None


def _method(tk, lang, i):
    sig = tk.sig
    name = sig[i].text
    if name in lang.keywords:
        return None
    j = i + 1
    if lang.generics_after_name and _is(tk, j, '<'):
        e = _skip_angles(tk, j)
        if e is None:
            return None
        j = e
    if not _is(tk, j, '('):
        return None
    close = tk.closer(j)
    o = _brace_after(tk, close + 1, lang.allow_eq_before_body, lang.brace_same_line)
    if o is None:
        return None
    p = i - 1
    if p >= 0:
        x = sig[p]
        if x.kind == 'punct':
            if x.text == ':':
                if p == 0 or sig[p - 1].kind != 'name' or sig[p - 1].text not in (
                        'public', 'private', 'protected', 'internal'):
                    return None
            elif x.text not in ('{', '}', ';', '>', ']', '*', '&', '::'):
                return None
        elif x.kind == 'name' and x.text in ('new', 'return', 'throw', 'case', 'default', 'else', 'do',
                                             'delete', 'typeof', 'sizeof', 'await', 'yield', 'in', 'of',
                                             'is', 'as'):
            return None
    return dict(name=name, start=i, body=(o + 1, tk.closer(o)), params=(j + 1, close), body_open=o)


def _keyword_function(tk, lang, i):
    sig = tk.sig
    n = len(sig)
    j = i + 1
    if j < n and _is(tk, j, '&', '*'):
        j += 1
    name = None
    if j < n and _is(tk, j, '<'):
        e = _skip_angles(tk, j)
        if e is None:
            return None
        j = e
    if j < n and sig[j].kind == 'name' and sig[j].text not in lang.keywords:
        name = sig[j].text
        j += 1
        while j + 1 < n and _is(tk, j, '.') and sig[j + 1].kind == 'name':
            name = sig[j + 1].text
            j += 2
        if _is(tk, j, '<', '['):
            e = _skip_angles(tk, j) if _is(tk, j, '<') else tk.closer(j) + 1
            if e is None:
                return None
            j = e
    if _is(tk, j, '('):
        close = tk.closer(j)
        o = _brace_after(tk, close + 1, lang.allow_eq_before_body, lang.brace_same_line)
        params = (j + 1, close)
    elif lang.keyword_no_parens and _is(tk, j, '{'):
        o = j
        params = (j, j)
    else:
        return None
    if o is None:
        return None
    return dict(name=name or _binding(tk, lang, i) or 'anonymous', start=i, body=(o + 1, tk.closer(o)),
                params=params, body_open=o)


_NOT_BEFORE = frozenset({'new', 'return', 'throw', 'case', 'default', 'else', 'do', 'delete', 'typeof',
                         'sizeof', 'await', 'yield', 'in', 'of', 'is', 'as'})


def _typed_function(tk, lang, i):
    """A definition written as `type name(params) { body }` or `name(params) { body }`."""
    sig = tk.sig
    name = sig[i].text
    if name in lang.keywords:
        return None
    j = i + 1
    if lang.generics_after_name and _is(tk, j, '<'):
        e = _skip_angles(tk, j)
        if e is None:
            return None
        j = e
    if not _is(tk, j, '('):
        return None
    close = tk.closer(j)
    q = close + 1
    if q < len(sig):
        y = sig[q]
        if y.kind == 'punct':
            if y.text not in ('{', '->', '&', '&&'):
                return None
        elif y.kind != 'name' or (y.text in lang.keywords and y.text not in lang.modifiers):
            return None
    o = _brace_after(tk, close + 1, lang.allow_eq_before_body, lang.brace_same_line)
    if o is None:
        return None
    p = i - 1
    if p >= 0:
        x = sig[p]
        if x.kind == 'punct':
            if x.text == ':':
                if p == 0 or sig[p - 1].kind != 'name' or sig[p - 1].text not in (
                        'public', 'private', 'protected', 'internal'):
                    return None
            elif x.text not in (('*', '&', '>', ']', '::', '?') if lang.typed_need_type
                                else ('{', '}', ';', '*', '&', '>', ']', '::', '?')):
                return None
        elif x.kind == 'name':
            if x.text in _NOT_BEFORE or (x.text in lang.keywords and x.text not in lang.type_words
                                         and x.text not in lang.modifiers):
                return None
        else:
            return None
    return dict(name=name, start=i, body=(o + 1, tk.closer(o)), params=(j + 1, close), body_open=o)


def _functions(tk, lang):
    out = []
    seen = set()
    for i, t in enumerate(tk.sig):
        if t.kind != 'name':
            continue
        f = None
        if t.text in lang.function_keywords:
            f = _keyword_function(tk, lang, i)
        if f is None and lang.method_style and t.text not in lang.function_keywords:
            f = _method(tk, lang, i)
        if f is None and lang.typed_functions and t.text not in lang.function_keywords:
            f = _typed_function(tk, lang, i)
        if f is not None and f['body'] not in seen:
            seen.add(f['body'])
            out.append(f)
    return out


def _header_brace(tk, j):
    """First brace at depth 0 after a paren-less loop header."""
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
            if depth == 0:
                return i
            depth += 1
        elif x == '}' and depth == 0:
            return None
        elif x == ';' and depth == 0:
            return None
    return None


def _loops(tk, lang):
    sig = tk.sig
    out = []
    words = set(lang.loop_keywords) | set(lang.foreach) | set(lang.block_loops)
    if lang.do_keyword:
        words.add(lang.do_keyword)
    for i, t in enumerate(sig):
        if t.kind != 'name' or t.text not in words:
            continue
        if t.text in lang.block_loops or t.text == lang.do_keyword:
            j = i + 1
            if not _is(tk, j, '{'):
                continue
            o = j
        elif lang.loop_parens and not (lang.for_in and t.text == 'for'):
            j = i + 1
            if j < len(sig) and sig[j].kind == 'name' and sig[j].text in ('await', 'each'):
                j += 1
            while j + 1 < len(sig) and sig[j].kind == 'name' and sig[j].text in lang.loop_skip_decl \
                    and sig[j + 1].kind == 'name':
                j += 2
            if not _is(tk, j, '('):
                continue
            o = _brace_after(tk, tk.closer(j) + 1)
        else:
            o = _header_brace(tk, i + 1)
        if o is None:
            continue
        c = tk.closer(o)
        out.append(dict(start=i, body=(o + 1, c), end=c))
    return out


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


def _param_item(tk, lang, s, e):
    sig = tk.sig
    style = lang.param_style
    if style == 'plain':
        return (sig[s].text, s, None) if sig[s].kind == 'name' else None
    if style == 'type_sigil':
        depth = 0
        for k in range(s, e):
            t = sig[k]
            if t.kind == 'punct':
                if t.text in OPEN:
                    depth += 1
                elif t.text in CLOSE:
                    depth -= 1
                elif depth == 0 and t.text == '=':
                    break
            elif t.kind == 'name' and depth == 0 and t.text.startswith(lang.sigil) \
                    and t.text != lang.sigil:
                return (t.text, k, None)
        return None
    if style == 'sigil':
        j = s
        while j < e and sig[j].kind == 'name' and sig[j].text in ('my', 'our', 'local', 'state'):
            j += 1
        if j < e and sig[j].kind == 'name':
            return (sig[j].text, j, None)
        return None
    if style == 'name_colon':
        j = s
        while j < e and sig[j].kind == 'name' and sig[j].text in (
                'val', 'var', 'let', 'mut', 'inout', 'noalias', 'comptime', 'ref', 'out', 'params',
                'this', 'readonly', 'final', 'const', 'weak', 'unowned', 'lazy', 'autoclosure',
                'escaping', 'borrowing', 'consuming', 'isolated', 'each', 'owned', 'lateinit', 'open',
                'internal', 'private', 'protected', 'public', 'override'):
            j += 1
        if j >= e or sig[j].kind != 'name' or sig[j].text in lang.keywords:
            return None
        name, idx = sig[j].text, j
        typ = None
        if j + 1 < e and _is(tk, j + 1, ':'):
            k = j + 2
            depth = 0
            ang = 0
            while k < e:
                x = sig[k]
                if x.kind == 'punct':
                    if x.text in OPEN:
                        depth += 1
                    elif x.text in CLOSE:
                        depth -= 1
                    elif depth == 0:
                        if x.text == '<':
                            ang += 1
                        elif x.text in ('>', '>>', '>>>'):
                            ang = max(0, ang - len(x.text))
                        elif ang == 0 and x.text == '=':
                            break
                k += 1
            typ = tk.text(j + 2, k - 1) if k > j + 2 else None
        return (name, idx, typ)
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
        elif t.kind == 'name' and depth == 0:
            last = (t.text, k)
    if last is None or (last[1] == s and last[0] not in lang.decl_keywords):
        return None
    return (last[0], last[1], tk.text(s, last[1]) if last[1] > s else None)


def _params(tk, lang, rng):
    a, b = rng
    out = []
    if b <= a:
        return out
    items = _split_args(tk, a, b)
    if items is None:
        return out
    for s, e in items:
        got = _param_item(tk, lang, s, e)
        if got is not None:
            out.append(got)
    return out


def _keyword_decl(tk, lang, info, s):
    sig = tk.sig
    n = len(sig)
    j = s + 1
    if j < n and sig[j].kind == 'name' and sig[j].text in ('mut', 'ref', 'out', 'in'):
        j += 1
    if (j + 2 < n and sig[j].kind == 'name' and sig[j + 1].kind == 'name'
            and sig[j + 1].text not in lang.keywords
            and (sig[j].text not in lang.keywords or sig[j].text in lang.type_words
                 or sig[j].text in lang.modifiers)
            and _is(tk, j + 2, '=', ';', ',', ':')):
        j += 1
    if j < n and _is(tk, j, '(', '['):
        close = tk.closer(j)
        for k in range(j + 1, close):
            if sig[k].kind == 'name' and sig[k].text not in lang.keywords and (k == j + 1 or _is(tk, k - 1, ',')):
                info._decl(sig[k].text, k, None)
        j = close + 1
        if _is(tk, j, '='):
            info.decl_eq.add(j)
            j = _skip_init(tk, j + 1)
        return j
    if j >= n or sig[j].kind != 'name' or sig[j].text in lang.keywords:
        return None
    while j < n and sig[j].kind == 'name' and sig[j].text not in lang.keywords:
        name_idx = j
        j += 1
        typ = None
        if _is(tk, j, ':'):
            e = j + 1
            depth = 0
            ang = 0
            while e < n:
                x = sig[e]
                if x.kind == 'punct':
                    if x.text in OPEN:
                        depth += 1
                    elif x.text in CLOSE:
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0:
                        if x.text == '<':
                            ang += 1
                        elif x.text in ('>', '>>', '>>>'):
                            ang = max(0, ang - len(x.text))
                        elif ang == 0 and x.text in ('=', ',', ';'):
                            break
                e += 1
            typ = tk.text(j + 1, e - 1) if e > j + 1 else None
            j = e
        info._decl(sig[name_idx].text, name_idx, _type_name(typ))
        if _is(tk, j, '='):
            info.decl_eq.add(j)
            j = _skip_init(tk, j + 1)
        if _is(tk, j, ',') and not (lang.asi and '\n' in tk.src[sig[j - 1].end:sig[j].start]):
            j += 1
            continue
        break
    return j


def _typed_decl(tk, lang, info, s):
    """Type name [= init] [, name [= init]]* ; at a statement start. Nothing is recorded unless it ends with ';'."""
    sig = tk.sig
    n = len(sig)
    j = s
    while j < n and sig[j].kind == 'name' and sig[j].text in lang.modifiers:
        j += 1
    type_start = j
    last = None
    depth = 0
    ang = 0
    k = j
    while k < n:
        t = sig[k]
        if t.kind == 'name':
            if depth == 0 and ang == 0:
                if t.text in lang.keywords and t.text not in lang.type_words:
                    return None
                last = (t.text, k)
            k += 1
            continue
        if t.kind != 'punct':
            return None
        x = t.text
        if x in OPEN:
            depth += 1
        elif x in CLOSE:
            if depth == 0:
                return None
            depth -= 1
        elif depth == 0:
            if x == '<':
                ang += 1
            elif x in ('>', '>>', '>>>'):
                if ang == 0:
                    return None
                ang -= len(x)
                if ang < 0:
                    return None
            elif ang == 0:
                if x in _TYPE_PUNCT:
                    pass
                elif x in ('=', ';'):
                    break
                else:
                    return None
        k += 1
    else:
        return None
    if last is None or last[1] == type_start:
        return None
    typ = _type_name(tk.text(type_start, last[1]))
    found = []
    eqs = []
    name_idx = last[1]
    e = name_idx + 1
    while True:
        if name_idx > 0 and _is(tk, name_idx - 1, *_QUALIFIERS):
            return None
        while e < n and _is(tk, e, '['):
            e = tk.closer(e) + 1
        found.append((sig[name_idx].text, name_idx, typ))
        if _is(tk, e, '='):
            eqs.append(e)
            e = _skip_init(tk, e + 1)
        if not _is(tk, e, ','):
            break
        k = e + 1
        if k >= n or sig[k].kind != 'name' or sig[k].text in lang.keywords:
            return None
        name_idx = k
        e = k + 1
    if not _is(tk, e, ';'):
        return None
    for name, idx, ty in found:
        info._decl(name, idx, ty)
    info.decl_eq.update(eqs)
    return e + 1


def _risky(tk, lang, param_openers=frozenset()):
    """Occurrences of names as call arguments or as receivers of method calls.

    A parameter list of a definition is not a call: the names it declares are
    not arguments of anything.
    """
    sig = tk.sig
    out = {}
    stack = []
    for i, t in enumerate(sig):
        if t.kind == 'punct':
            if t.text == '(':
                p = i - 1
                is_call = p >= 0 and ((sig[p].kind == 'name' and sig[p].text not in lang.keywords
                                       and sig[p].text not in lang.control) or _is(tk, p, ')', ']'))
                if not is_call and lang.bang_calls and p >= 1 and _is(tk, p, '!') \
                        and sig[p - 1].kind == 'name':
                    is_call = True
                if i in param_openers:
                    is_call = False
                stack.append(is_call)
            elif t.text == ')' and stack:
                stack.pop()
        elif t.kind == 'name':
            if any(stack):
                out.setdefault(t.text, []).append(i)
            elif _is(tk, i + 1, '.', '->', '::', '?.') and _name(tk, i + 2) and _is(tk, i + 3, '('):
                out.setdefault(t.text, []).append(i)
    return out


class _Info:
    def __init__(self, tk, lang):
        self.tk = tk
        self.lang = lang
        self.functions = _functions(tk, lang)
        self.loops = _loops(tk, lang)
        self.owner = owners(tk, self.functions)
        body_opens = {f['body_open'] for f in self.functions}
        sig = tk.sig
        self.kind_at = [None] * len(sig)
        self.type_word_at = [None] * len(sig)
        stack = []
        words = []
        for i, t in enumerate(sig):
            self.kind_at[i] = stack[-1] if stack else None
            self.type_word_at[i] = next((w for w in reversed(words) if w), None)
            if t.kind == 'punct' and t.text == '{':
                word = _type_word(sig, i, lang)
                stack.append('func' if i in body_opens else ('type' if word else 'block'))
                words.append(word)
            elif t.kind == 'punct' and t.text == '}' and stack:
                stack.pop()
                words.pop()
        self.function_names = {f['name'] for f in self.functions if f['name']}
        self.type_names = {sig[i + 1].text for i, t in enumerate(sig[:-1])
                           if t.kind == 'name' and t.text in lang.type_keywords and sig[i + 1].kind == 'name'}
        self.decls = {}
        self.decl_eq = set()
        self.writes = {}
        param_openers = {f['params'][0] - 1 for f in self.functions if f['params'][1] > f['params'][0]}
        self.risky = _risky(tk, lang, param_openers) if lang.mutation_via_call else {}
        self._declarations()
        self._writes_scan()

    def _decl(self, name, idx, typ):
        self.decls.setdefault(name, []).append((idx, typ))

    def decl_type(self, name):
        entries = self.decls.get(name)
        return entries[0][1] if entries and len(entries) == 1 else None

    def stable_names(self, start):
        return {name for name, entries in self.decls.items()
                if len(entries) == 1 and not self.writes.get(name) and entries[0][0] < start}

    def risky_outside(self, names, s, e):
        return any(k < s or k > e for name in names for k in self.risky.get(name, ()))

    def _declarations(self):
        tk = self.tk
        lang = self.lang
        sig = tk.sig
        for f in self.functions:
            for name, idx, typ in _params(tk, lang, f['params']):
                self._decl(name, idx, _type_name(typ))
        seen = {}
        for i, t in enumerate(sig):
            if t.kind != 'name' or not _stmt_start(tk, i, lang):
                continue
            if t.text in lang.decl_keywords:
                j = _keyword_decl(tk, lang, self, i)
            elif lang.typed_decls:
                j = _typed_decl(tk, lang, self, i)
            else:
                continue
            if j is not None and j > i:
                seen[i] = j
        if lang.implicit_locals:
            buckets = {id(f): {name for name, _, _ in _params(tk, lang, f['params'])} for f in self.functions}
            for i, t in enumerate(sig):
                if t.kind != 'punct' or i in self.decl_eq or i in seen:
                    continue
                if t.text not in lang.assign_ops and t.text not in lang.super_assign:
                    continue
                owner = self.owner[i]
                if owner is None:
                    continue
                root = _assign_root(tk, lang, i)
                if root is None:
                    continue
                name, idx = root
                if name in buckets.setdefault(id(owner), set()) or name in self.decls \
                        or t.text in lang.super_assign:
                    continue
                self._decl(name, idx, None)
                self.decl_eq.add(i)
                buckets[id(owner)].add(name)

    def _writes_scan(self):
        tk = self.tk
        lang = self.lang
        sig = tk.sig
        n = len(sig)
        for i, t in enumerate(sig):
            if t.kind != 'punct':
                continue
            if t.text in lang.assign_ops or t.text in lang.super_assign:
                if i not in self.decl_eq:
                    root = _assign_root(tk, lang, i)
                    if root is not None:
                        self.writes[root[0]] = self.writes.get(root[0], 0) + 1
            elif t.text in lang.incdec:
                for q in (i - 1, i + 1):
                    if 0 <= q < n and sig[q].kind == 'name':
                        if q >= 1 and _is(tk, q - 1, *_QUALIFIERS):
                            if lang.member_write_unstable:
                                root = _chain_root(tk, lang, q)
                                if root is not None:
                                    self.writes[root] = self.writes.get(root, 0) + 1
                        elif sig[q].text not in lang.keywords:
                            self.writes[sig[q].text] = self.writes.get(sig[q].text, 0) + 1
            elif lang.address_of and t.text == '&' and (lang.address_of == 'always' or _unary(tk, lang, i)):
                if i + 1 < n and sig[i + 1].kind == 'name' and sig[i + 1].text not in lang.keywords:
                    self.writes[sig[i + 1].text] = self.writes.get(sig[i + 1].text, 0) + 1


# ---- rules -----------------------------------------------------------------

def _matches_after(tk, i, toks):
    """Tokens that follow a call; None in toks stands for any name."""
    sig = tk.sig
    if i + len(toks) > len(sig):
        return False
    for k, t in enumerate(toks):
        x = sig[i + k]
        if t is None:
            if x.kind != 'name':
                return False
        elif x.text != t:
            return False
    return True


def _in_ghost_declaration(tk, lang, k):
    """True when the call at k initialises a declaration that GHOST itself wrote."""
    stem = lang.alias.split('{', 1)[0]
    sig = tk.sig
    for j in range(k - 1, max(-1, k - 40), -1):
        t = sig[j]
        if t.kind == 'punct' and t.text in (';', '{', '}'):
            return False
        if t.kind == 'name' and stem in t.text:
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
                if k < 0 or sig[k].kind != 'name' or (k >= 1 and _is(tk, k - 1, *_QUALIFIERS)):
                    continue
                if rule.receiver_type is not None and info.decl_type(sig[k].text) != rule.receiver_type:
                    continue
                recv = k
                toks = form[1:]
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
            if rule.after:
                if not _matches_after(tk, tail_end + 1, rule.after):
                    continue
                if rule.after_paren and not _is(tk, tail_end + 1 + len(rule.after), '('):
                    continue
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
                while span_start >= 2 and _is(tk, span_start - 1, '.', '::') \
                        and sig[span_start - 2].kind == 'name':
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
            if hit is None:
                i += 1
                continue
            calls.append(hit)
            i = hit[1] + 1
        if not calls or len(calls) > 10:
            continue
        local = info.owner[f['start']] is not None
        member = info.kind_at[f['start']] == 'type'
        # A body that takes no member field, such as an interface, gets the file-scope declaration.
        bare = member and not local and info.type_word_at[f['start']] in lang.no_field_types
        lines = []
        for _, _, alias, rule, _, fields in calls:
            template = rule.decl
            if rule.scope != 'function':
                template = rule.local_decl if local else (rule.decl if member and not bare else rule.decl_top)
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
            if bare:
                anchor = _header_end(tk, lang, _member_start(tk, _enclosing_type_open(tk, f['start'])))
            else:
                anchor = _member_start(tk, f['start'])
                if not local and not member:
                    anchor = _header_end(tk, lang, anchor)
            at = insert_offset(tk, anchor)
            edits.append((at, at, ''.join(line + eol + eol for line in lines)))

        def build(subset):
            return rewrite(src, lang.spec, [(sig[s].start, sig[e].end, usage)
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
            out.append(Site(f['name'], sig[calls[0][0]].line, calls[0][3].family, calls[0][3].reason, variants))
    return out


def _pure_method(tk, lang, i, stable):
    pure = lang.pure
    if pure is None or not pure.methods:
        return None
    sig = tk.sig
    if (_name(tk, i) not in pure.methods or not _is(tk, i + 1, '(') or not _is(tk, i + 2, ')')
            or not _is(tk, i - 1, '.', '->', '::')):
        return None
    k = i - 2
    if k < 0 or sig[k].kind != 'name' or (k >= 1 and _is(tk, k - 1, *_QUALIFIERS)):
        return None
    if sig[k].text not in stable:
        return None
    return (k, i + 2, (sig[k].text,), None)


def _pure_function(tk, lang, info, i, stable):
    pure = lang.pure
    if pure is None or not pure.functions:
        return None
    sig = tk.sig
    t = sig[i]
    for pkg, fname, lo, hi, *rest in pure.functions:
        decl = rest[0] if rest else None
        if pkg is None:
            if t.text != fname or not _is(tk, i + 1, '('):
                continue
            opener = i + 1
            callee = fname
        else:
            if (t.text != pkg or not _is(tk, i + 1, '.', '::', '->') or _name(tk, i + 2) != fname
                    or not _is(tk, i + 3, '(')):
                continue
            opener = i + 3
            callee = pkg
        if callee in info.decls or info.writes.get(callee):
            continue
        if (fname if pkg is None else pkg) in info.function_names \
                or (pkg is not None and pkg in info.type_names):
            continue
        close = tk.closer(opener)
        args = _split_args(tk, opener + 1, close)
        if args is None or not lo <= len(args) <= hi:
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
    stable = info.stable_names(lp['start'])
    if not stable:
        return None
    for i in range(a, b):
        if tk.sig[i].kind != 'name':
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
        prev = i - 1
        if (prev >= 1 and _is(tk, prev, ':') and sig[prev - 1].kind == 'name'
                and tk.at_line_start(sig[prev - 1].start)
                and sig[prev - 1].text not in ('case', 'default', 'public', 'private', 'protected')):
            start = prev - 1
        elif not _stmt_start(tk, i, lang):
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
        new = rewrite(src, lang.spec, edits)
        if new is not None:
            fn = info.owner[i]
            out.append(Site(fn['name'] if fn else 'module', line, 'invariant', lang.reason_invariant,
                            {'invariant_%d' % line: new}))
    return out


def make(lang, prepare=None, extra=None):
    """Build a language pack module from its configuration.

    prepare(src) may return a per-file configuration, for example one whose
    pure functions exclude names the file defines themselves. extra(tk, info,
    cfg) may return additional sites that the two built-in rules do not cover.
    """
    def discover(src, path=''):
        cfg = prepare(src) if prepare is not None else lang
        tk = Tokens(src, Lexer(cfg.spec).lex(src))
        info = _Info(tk, cfg)
        sites = _construct_sites(tk, cfg, info) + _invariant_sites(tk, cfg, info)
        if extra is not None:
            sites = sites + list(extra(tk, info, cfg))
        return sorted(sites, key=lambda s: s.line)

    families = tuple(dict.fromkeys([c.family for c in lang.constructs] + (['invariant'] if lang.pure else [])))
    return SimpleNamespace(LANGUAGE=lang.code, NAME=lang.name, EXTENSIONS=lang.extensions,
                           SKIP_DIRS=lang.skip_dirs, FAMILIES=families, SPEC=lang.spec,
                           CONFIG=lang, discover=discover)
