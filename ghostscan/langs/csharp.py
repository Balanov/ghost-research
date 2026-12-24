"""C#: construct once, hoist a pure loop invariant."""
import re
from dataclasses import replace

from ..c_like import C_OPERATORS, Construct, Lang, Pure, interpolated, make, verbatim
from ..core import Spec

KEYWORDS = frozenset('''abstract as base bool break byte case catch char checked class const continue
decimal default delegate do double else enum event explicit extern false finally fixed float for foreach
goto if implicit in int interface internal is lock long namespace new null object operator out override
params private protected public readonly ref return sbyte sealed short sizeof stackalloc static string
struct switch this throw true try typeof uint ulong unchecked unsafe ushort using virtual void volatile
while'''.split())

SPEC = Spec(line_comments=('//',), block_comments=(('/*', '*/', False),), char_literals=True,
            name_start='_@', name_part='_@', operators=C_OPERATORS, specials=(verbatim, interpolated),
            unsupported=(lambda src, i: src.startswith('"""', i),))

# The qualified name keeps a patch compilable in a file that never imports
# System.Text.RegularExpressions, which is the usual case for a file that only calls Regex.IsMatch.
_FIELD = ('private static readonly System.Text.RegularExpressions.Regex {alias} = '
          'new System.Text.RegularExpressions.Regex({args});')
_FIELD1 = ('private static readonly System.Text.RegularExpressions.Regex {alias} = '
           'new System.Text.RegularExpressions.Regex({arg1});')
_REASON = ('Build the same Regex once. The static Regex methods use a small process-wide cache, so a '
           'static field avoids the lookup and the lock on every call; check startup cost.')

CONSTRUCTS = (
    Construct('regex', 'pattern', (('new', 'Regex'),), _FIELD, _REASON, arg_counts=(1, 2)),
    Construct('regex', 'pattern', (('Regex', '.', 'IsMatch'),), _FIELD1, _REASON, arg_counts=(2,), arg=1,
              usage='{alias}.IsMatch({arg0})'),
    Construct('regex', 'pattern', (('Regex', '.', 'Replace'),), _FIELD1, _REASON, arg_counts=(3,), arg=1,
              usage='{alias}.Replace({arg0}, {arg2})'),
    Construct('regex', 'pattern', (('Regex', '.', 'Match'),), _FIELD1, _REASON, arg_counts=(2,), arg=1,
              usage='{alias}.Match({arg0})'),
    Construct('regex', 'pattern', (('Regex', '.', 'Matches'),), _FIELD1, _REASON, arg_counts=(2,), arg=1,
              usage='{alias}.Matches({arg0})'),
    Construct('regex', 'pattern', (('Regex', '.', 'Split'),), _FIELD1, _REASON, arg_counts=(2,), arg=1,
              usage='{alias}.Split({arg0})'),
)

CONFIG = Lang(
    code='csharp', name='C#', extensions=('.cs',), spec=SPEC, keywords=KEYWORDS,
    method_style=True, generics_after_name=True, foreach=('foreach',),
    decl_keywords=('var',), typed_decls=True,
    modifiers=frozenset({'public', 'private', 'protected', 'internal', 'static', 'readonly', 'const',
                         'volatile', 'extern', 'unsafe', 'new', 'partial', 'required', 'virtual',
                         'override', 'abstract', 'sealed', 'async', 'ref'}),
    type_words=frozenset({'bool', 'byte', 'char', 'decimal', 'double', 'float', 'int', 'long', 'object',
                          'sbyte', 'short', 'string', 'uint', 'ulong', 'ushort', 'void', 'dynamic',
                          'nint', 'nuint'}),
    type_keywords=frozenset({'class', 'struct', 'interface', 'enum', 'record'}),
    no_field_types=frozenset({'interface'}),
    constructs=CONSTRUCTS,
    pure=Pure(methods=frozenset({'ToLower', 'ToUpper', 'Trim', 'ToLowerInvariant', 'ToUpperInvariant'}),
              functions=(('int', 'Parse', 1, 1), ('double', 'Parse', 1, 1), ('bool', 'Parse', 1, 1),
                         ('string', 'IsNullOrEmpty', 1, 1), ('string', 'IsNullOrWhiteSpace', 1, 1),
                         ('Math', 'Abs', 1, 1), ('Math', 'Ceiling', 1, 1), ('Math', 'Floor', 1, 1),
                         ('Math', 'Round', 1, 1), ('Math', 'Max', 2, 2), ('Math', 'Min', 2, 2),
                         ('Math', 'Sqrt', 1, 1), ('Math', 'Pow', 2, 2))),
    inv_decl='var {alias} = {expr};',
)

_OWN_REGEX = re.compile(r'\b(?:class|struct|interface|enum|record)\s+Regex\b')


def prepare(src):
    """A file that declares its own Regex type is left alone."""
    return replace(CONFIG, constructs=()) if _OWN_REGEX.search(src) else CONFIG


_PACK = make(CONFIG, prepare=prepare)
LANGUAGE, NAME, EXTENSIONS, SKIP_DIRS, FAMILIES, SPEC, discover = (
    _PACK.LANGUAGE, _PACK.NAME, _PACK.EXTENSIONS, _PACK.SKIP_DIRS, _PACK.FAMILIES, _PACK.SPEC,
    _PACK.discover)
