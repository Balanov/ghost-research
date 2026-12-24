"""Rust: compile a regex once in a function-local static, hoist a pure loop invariant."""
from dataclasses import replace

from ..c_like import C_OPERATORS, Construct, Lang, Pure, make, raw_rust
from ..core import CLOSE, OPEN, LexError, Lexer, Spec

KEYWORDS = frozenset('''abstract as async await become box break const continue crate do dyn else enum
extern false final fn for gen if impl in let loop macro match mod move mut override priv pub ref return
self Self static struct super trait true try type typeof unsafe unsized use virtual where while yield
_'''.split())

METHODS = frozenset({'len', 'is_empty', 'to_lowercase', 'to_uppercase', 'trim', 'trim_start', 'trim_end'})

RUST_OPERATORS = C_OPERATORS + ('..=', '..')


def rust_char(src, i):
    """End of a char literal at i, or None when the quote starts a lifetime."""
    n = len(src)
    if i + 1 >= n:
        raise LexError('unterminated character literal')
    c = src[i + 1]
    if c == '\\':
        j = i + 2
        if j >= n:
            raise LexError('unterminated character literal')
        e = src[j]
        if e == 'u' and src.startswith('{', j + 1):
            k = src.find('}', j + 2)
            if k < 0:
                raise LexError('unterminated character escape')
            j = k + 1
        elif e == 'x':
            j += 3
        elif e in 'uU':
            j += 1
            while j < n and src[j].isalnum():
                j += 1
        else:
            j += 1
        if j < n and src[j] == "'":
            return j + 1
        raise LexError('unterminated character literal')
    if c == '\n' or c == "'":
        raise LexError('unterminated character literal')
    if i + 2 < n and src[i + 2] == "'":
        return i + 3
    return None


def rust_string(src, i):
    """A double-quoted string; Rust strings may span lines."""
    if src[i] != '"':
        return None
    j = i + 1
    n = len(src)
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
        elif c == '"':
            return j + 1, 'string'
        else:
            j += 1
    raise LexError('unterminated string')


def byte_literal(src, i):
    """b"text" and b'x'."""
    if src.startswith('b"', i):
        return rust_string(src, i + 1)
    if src.startswith("b'", i):
        end = rust_char(src, i + 1)
        if end is None:
            raise LexError('unterminated byte literal')
        return end, 'char'
    return None


def raw_ident(src, i):
    """r#name: an identifier that happens to be a keyword."""
    if not src.startswith('r#', i):
        return None
    j = i + 2
    if j >= len(src) or not (src[j].isalpha() or src[j] == '_'):
        return None
    j += 1
    while j < len(src) and (src[j].isalnum() or src[j] == '_'):
        j += 1
    return j, 'name'


def lifetime(src, i):
    """'a, 'static, '_ are tokens of their own; 'x' and '\\n' stay char literals."""
    if src[i] != "'":
        return None
    end = rust_char(src, i)
    if end is not None:
        return end, 'char'
    j = i + 1
    if j >= len(src) or not (src[j].isalpha() or src[j] == '_'):
        raise LexError('unexpected character after quote')
    j += 1
    while j < len(src) and (src[j].isalnum() or src[j] == '_'):
        j += 1
    return j, 'punct'


def c_literal(src, i):
    """C-string literals c"..." and cr"..." / cr#"..."#."""
    if src.startswith('c"', i):
        return rust_string(src, i + 1)
    if src.startswith('cr', i) and not (src[i + 2:i + 3].isalnum() or src[i + 2:i + 3] == '_'):
        return raw_rust(src, i + 1)
    return None


SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', True),), char_literals=True,
            operators=RUST_OPERATORS,
            specials=(raw_rust, byte_literal, c_literal, rust_string, raw_ident, lifetime))

_REASON = ('Compile the same regular expression once in a function-local static: the pattern is compiled on '
           'first use and OnceLock lets every caller share it safely across threads. A bad pattern still '
           'panics on every call, as before, so check start-up cost.')
_REASON_INV = ('Call the same pure method once before the loop instead of on every iteration. The receiver is '
               'never changed in this file, so the result should be the same each time; check mutation, '
               'aliasing, locale, panics and empty values.')

# The qualified type keeps a patch compilable in a file that calls regex::Regex::new without importing Regex.
_DECL = 'static {alias}: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();'
_INIT = '{alias}.get_or_init(|| {callee}({args}){tail})'
_RECV = (('Regex', '::', 'new'),)
# Methods that read a Regex through a shared reference: a call on the OnceLock's reference is the
# same call, so the temporary needs no clone. Any other use gets an owned Regex, as before.
_REGEX_METHODS = ('is_match', 'find', 'captures', 'split', 'splitn', 'replace', 'replace_all',
                  'shortest_match', 'find_iter', 'captures_iter')
_TAILS = (('.', 'unwrap'), ('.', 'expect'))
_CONSTRUCTS = tuple(
    Construct('regex', 'pattern', _RECV, _DECL, _REASON, scope='function', tail=tail, tail_paren=True,
              after=('.', name), after_paren=True, usage=_INIT)
    for tail in _TAILS for name in _REGEX_METHODS
) + tuple(
    Construct('regex', 'pattern', _RECV, _DECL, _REASON, scope='function', tail=tail, tail_paren=True,
              usage=_INIT + '.clone()')
    for tail in _TAILS
)
_UNWRAP_ONLY = tuple(rule for rule in _CONSTRUCTS if rule.tail == ('.', 'unwrap'))
_PURE = Pure(methods=METHODS, functions=())

CONFIG = Lang(
    code='rust', name='Rust', extensions=('.rs',), spec=SPEC, keywords=KEYWORDS,
    skip_dirs=('target', 'vendor'),
    function_keywords=('fn',), decl_keywords=('let',), param_style='name_colon',
    loop_keywords=('while', 'for'), loop_parens=False, for_in=True, block_loops=('loop',), do_keyword=None,
    mutation_via_call=True, bang_calls=True, member_write_unstable=True,
    type_keywords=frozenset({'struct', 'enum', 'union', 'trait', 'impl', 'type', 'mod'}),
    constructs=_CONSTRUCTS, pure=_PURE, inv_decl='let {alias} = {expr};',
    alias='_GHOST_{KIND}_{line}_{col}', reason_invariant=_REASON_INV,
)

_DECL_KEYWORDS = frozenset({'struct', 'enum', 'union', 'type', 'trait', 'fn', 'mod'})


def _declared(toks):
    """Names the file declares itself as a type, function, module or macro."""
    sig = [t for t in toks if t.kind not in ('ws', 'comment')]
    names = set()
    for i, t in enumerate(sig):
        if t.kind != 'name':
            continue
        if t.text in _DECL_KEYWORDS and i + 1 < len(sig) and sig[i + 1].kind == 'name':
            names.add(sig[i + 1].text)
        elif (t.text == 'macro_rules' and i + 2 < len(sig) and sig[i + 1].text == '!'
              and sig[i + 2].kind == 'name'):
            names.add(sig[i + 2].text)
    return names


def _non_literal_expect(sig):
    """True when a Regex::new(...).expect(...) call passes anything but one string literal."""
    n = len(sig)
    for i, t in enumerate(sig):
        if t.kind != 'name' or t.text != 'Regex':
            continue
        if not (i + 3 < n and sig[i + 1].text == '::' and sig[i + 2].text == 'new'
                and sig[i + 3].kind == 'punct' and sig[i + 3].text == '('):
            continue
        close = _close_of(sig, i + 3)
        if close is None or close + 3 >= n:
            continue
        if not (sig[close + 1].text == '.' and sig[close + 2].text == 'expect'
                and sig[close + 3].kind == 'punct' and sig[close + 3].text == '('):
            continue
        end = _close_of(sig, close + 3)
        if end is None:
            continue
        if end - close - 4 != 1 or sig[close + 4].kind != 'string':
            return True
    return False


def _close_of(sig, opener):
    depth = 0
    for k in range(opener, len(sig)):
        t = sig[k]
        if t.kind != 'punct':
            continue
        if t.text in OPEN:
            depth += 1
        elif t.text in CLOSE:
            depth -= 1
            if depth == 0:
                return k
    return None


def prepare(src):
    toks = Lexer(SPEC).lex(src)
    names = _declared(toks)
    constructs = _CONSTRUCTS
    if 'Regex' in names or 'OnceLock' in names:
        constructs = ()
    else:
        sig = [t for t in toks if t.kind not in ('ws', 'comment')]
        if _non_literal_expect(sig):
            constructs = _UNWRAP_ONLY
    methods = METHODS - names
    pure = _PURE if methods == METHODS else Pure(methods=frozenset(methods), functions=())
    if constructs == _CONSTRUCTS and pure == _PURE:
        return CONFIG
    return replace(CONFIG, constructs=constructs, pure=pure)


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
