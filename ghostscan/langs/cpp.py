"""C++: hoist a pure loop invariant, or make a constant std::regex a local static.

Syntactic hypotheses only; the scanner never compiles or runs the source it reads.

The regex rule only rewrites a function-body statement `std::regex name("literal");`
into `static const std::regex name("literal");`. It is expressed through the
engine's extra hook because the shape is a declaration, not a call. Other
constructions (assignment, brace initialisation, multiple arguments, nested
blocks and lambdas) are deliberately left alone.
"""
import re

from ..c_like import C_OPERATORS, Lang, Pure, make, prefixed, raw_cpp
from ..core import LexError, Site, Spec, is_punct as _is, name_at as _name, rewrite

KEYWORDS = frozenset('''alignas alignof and and_eq asm auto bitand bitor bool break case catch char
char8_t char16_t char32_t class compl concept const consteval constexpr constinit const_cast continue
co_await co_return co_yield decltype default delete do double dynamic_cast else enum explicit export
extern false float for friend goto if inline int long mutable namespace new noexcept not not_eq nullptr
operator or or_eq private protected public register reinterpret_cast requires return short signed sizeof
static static_assert static_cast struct switch template this thread_local throw true try typedef typeid
typename union unsigned using virtual void volatile wchar_t while xor xor_eq'''.split())

TYPE_WORDS = frozenset('''auto bool char char8_t char16_t char32_t const constexpr decltype double enum
extern float inline int long mutable register short signed static struct class typename union unsigned
void volatile wchar_t'''.split())

MODIFIERS = frozenset('''const constexpr consteval constinit explicit extern friend inline mutable
override final register static thread_local virtual volatile noexcept'''.split())


def preprocessor(src, i):
    """A preprocessor line, with backslash-newline continuations and comments, as one comment token."""
    if src[i] != '#':
        return None
    start = src.rfind('\n', 0, i) + 1
    if src[start:i].strip():
        return None
    n = len(src)
    j = i
    while j < n:
        c = src[j]
        if c == '\\' and src[j + 1:j + 2] == '\n':
            j += 2
            continue
        if c == '\\' and src[j + 1:j + 3] == '\r\n':
            j += 3
            continue
        if c == '\n':
            return j, 'comment'
        if src.startswith('/*', j):
            end = src.find('*/', j + 2)
            if end < 0:
                raise LexError('unterminated comment')
            j = end + 2
            continue
        j += 1
    return n, 'comment'


_SEPARATED = re.compile(r"(?:0[xX][0-9a-fA-F']+|0[bB][01']+|(?:\d[\d']*(?:\.[\d']*)?|\.\d[\d']*)"
                         r"(?:[eE][+-]?\d+)?)[a-zA-Z]*")


def separated_number(src, i):
    """A C++14 numeral with digit separators, such as 1'000'000 or 0xFF'FF."""
    m = _SEPARATED.match(src, i)
    if m is None or "'" not in m.group(0):
        return None
    return m.end(), 'number'


SPEC = Spec(
    line_comments=('//',),
    block_comments=(('/*', '*/', False),),
    char_literals=True,
    operators=C_OPERATORS,
    specials=(preprocessor, raw_cpp, prefixed(('u8', 'u', 'U', 'L')), separated_number),
)

REASON_INVARIANT = (
    'Candidate invariant: the call only reads its arguments and no code in the file changes them, '
    'so it can be computed before the loop. Check that the call has no side effects or exceptions '
    'on the first call, that the loop may run zero times, that the receiver of size() or length() '
    'really returns a stored value, and that copying the result into a const auto value (std::min '
    'and std::max return a reference) is acceptable.'
)

_REGEX_REASON = (
    'The declaration is turned into a function-local static, which is initialised once and is '
    'thread-safe since C++11. A bad pattern still throws, now on the first call; check first-call '
    'start-up cost and whether the name is bound to a non-const reference.'
)

CONFIG = Lang(
    code='cpp', name='C++',
    extensions=('.cpp', '.cc', '.cxx', '.c++', '.hpp', '.hh', '.hxx', '.ipp', '.inl'),
    spec=SPEC, keywords=KEYWORDS,
    typed_functions=True, generics_after_name=True, typed_decls=True, param_style='type_first',
    mutation_via_call=True, member_write_unstable=True, address_of=True,
    modifiers=MODIFIERS, type_words=TYPE_WORDS,
    type_keywords=frozenset({'class', 'struct', 'union', 'enum'}),
    pure=Pure(
        methods=frozenset({'size', 'length'}),
        functions=(
            ('std', 'stoi', 1, 1), ('std', 'stol', 1, 1), ('std', 'stod', 1, 1),
            ('std', 'abs', 1, 1), ('std', 'fabs', 1, 1), ('std', 'sqrt', 1, 1),
            ('std', 'floor', 1, 1), ('std', 'ceil', 1, 1), ('std', 'round', 1, 1),
            ('std', 'pow', 2, 2), ('std', 'min', 2, 2), ('std', 'max', 2, 2),
        ),
    ),
    inv_decl='const auto {alias} = {expr};',
    reason_invariant=REASON_INVARIANT,
)


def _string_literal(text):
    """True when the first quote in a literal token is a double quote (not a char literal)."""
    for ch in text:
        if ch in '"\'':
            return ch == '"'
    return False


def _method_receiver(tk, name):
    """True when name is the receiver of a method call somewhere in the file."""
    sig = tk.sig
    n = len(sig)
    for k, t in enumerate(sig):
        if t.kind != 'name' or t.text != name:
            continue
        if k + 3 < n and _is(tk, k + 1, '.', '->') and sig[k + 2].kind == 'name' and _is(tk, k + 3, '('):
            return True
    return False


def _regex_sites(tk, info, cfg):
    """`std::regex name("literal");` as the first token of a statement directly in a function body."""
    sig = tk.sig
    src = tk.src
    out = []
    for fn in info.functions:
        a, b = fn['body']
        i = a
        while i < b:
            prev = sig[i - 1] if i > 0 else None
            ok = (
                i + 7 < b
                and info.owner[i] is fn
                and info.kind_at[i] == 'func'
                and prev is not None and prev.kind == 'punct' and prev.text in ('{', ';', '}')
                and sig[i].kind == 'name' and sig[i].text == 'std'
                and _is(tk, i + 1, '::')
                and _name(tk, i + 2) == 'regex'
                and sig[i + 3].kind == 'name' and sig[i + 3].text not in cfg.keywords
                and _is(tk, i + 4, '(')
                and sig[i + 5].kind == 'string' and _string_literal(sig[i + 5].text)
                and _is(tk, i + 6, ')')
                and _is(tk, i + 7, ';')
            )
            if not ok:
                i += 1
                continue
            name = sig[i + 3].text
            if info.writes.get(name) or _method_receiver(tk, name):
                i += 8
                continue
            line = sig[i].line
            new = rewrite(src, cfg.spec, [(sig[i].start, sig[i].start, 'static const ')])
            if new is not None:
                out.append(Site(fn['name'], line, 'regex', _REGEX_REASON,
                                {'static_const_%d' % line: new}))
            i += 8
    return out


_PACK = make(CONFIG, extra=_regex_sites)
FAMILIES = ('regex', 'invariant')
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.SPEC, _PACK.discover)
