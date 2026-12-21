"""GHOST 01: explicit first-match policies and a conservative syntax census.

The benchmark admits immutable-in-use lists of (str, ordinal) rows and str
queries only. No general-purpose code transformation is attempted here.
"""
import ast


def scan(rows, keys):
    out = []
    for key in keys:
        for row in rows:
            if row[0] == key:
                out.append(row)
                break
        else:
            out.append(None)
    return out


def eager(rows, keys):
    lookup = {}
    for row in rows:
        lookup.setdefault(row[0], row)
    return [lookup.get(key) for key in keys]


def defer(rows, keys):
    out = []
    budget = 4 * len(rows)
    for i, key in enumerate(keys):
        if budget <= 0:
            out.extend(eager(rows, keys[i:]))
            break
        for j, row in enumerate(rows):
            if row[0] == key:
                out.append(row)
                budget -= j + 1
                break
        else:
            out.append(None)
            budget -= len(rows)
    return out


METHODS = {'scan': scan, 'eager': eager, 'defer': defer}


def check(rows, keys, result):
    reference = [next((r for r in rows if r[0] == k), None) for k in keys]
    if len(result) != len(reference) or any(a is not b for a, b in zip(reference, result)):
        raise ValueError('First-match identity mismatch')


def cases(manifests):
    tasks = {}
    for name, versions in manifests.items():
        rows = [(p, i) for i, p in enumerate(versions['old'])]
        keys = versions['new']
        tasks[name, 'all'] = rows, keys
        tasks[name, 'single'] = rows, keys[:1]
        tasks[name, 'repeat'] = rows, keys[:1] * len(keys)
    rows = [(str(i), i) for i in range(1024)]
    tasks['control', 'first'] = rows, ['0'] * 128
    tasks['control', 'last'] = rows, ['1023'] * 128
    return tasks


def _in_loop(node, parents):
    for_scopes = (ast.ListComp, ast.DictComp, ast.SetComp, ast.GeneratorExp)
    boundaries = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
    while node in parents:
        child, node = node, parents[node]
        if isinstance(node, boundaries):
            return False
        if isinstance(node, (ast.For, ast.AsyncFor)) and child in node.body:
            return True
        if isinstance(node, for_scopes):
            # The iterable of the first generator is evaluated only once.
            if child is not node.generators[0]:
                return True
            # Ignore first-generator filters here: a deliberate undercount.
    return False


def _named(expr, name):
    return isinstance(expr, ast.Name) and expr.id == name


def sites(source):
    """Return (lineno, narrow) pairs. No imports, evaluation or binding claims."""
    tree = ast.parse(source)
    parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _named(node.func, 'next')
                and len(node.args) == 2 and not node.keywords):
            continue
        gen = node.args[0]
        if not isinstance(gen, ast.GeneratorExp) or len(gen.generators) != 1:
            continue
        clause = gen.generators[0]
        if clause.is_async or not isinstance(clause.target, ast.Name) or len(clause.ifs) != 1:
            continue
        eq = clause.ifs[0]
        if not (isinstance(eq, ast.Compare) and len(eq.ops) == 1 and isinstance(eq.ops[0], ast.Eq)):
            continue
        var = clause.target.id
        lhs, rhs = eq.left, eq.comparators[0]
        def field(expr):
            return isinstance(expr, (ast.Attribute, ast.Subscript)) and _named(expr.value, var)
        matching = ((field(lhs) and isinstance(rhs, ast.Name) and rhs.id != var)
                    or (field(rhs) and isinstance(lhs, ast.Name) and lhs.id != var))
        narrow = (matching and _named(gen.elt, var) and isinstance(clause.iter, ast.Name)
                  and _in_loop(node, parents))
        found.append((node.lineno, narrow))
    return sorted(found)
