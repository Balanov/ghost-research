"""Lua: what the scanner must find, patch and leave alone.

Every expectation is written by hand: function name, line, family, sorted
variant names and the exact patched text. The compile test checks every
fixture and every patched fixture with luac -p in one invocation.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghostscan.core import LexError, StructureError
from ghostscan.langs import lua


# name, source, [(function, line, family, sorted variants)], {variant: patched source}
CASES = [
    ('for_lower', '''local function norm(prefix, items)
    local out = {}
    for i = 1, #items do
        out[i] = string.lower(prefix) .. items[i]
    end
    return out
end
''', [('norm', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function norm(prefix, items)
    local out = {}
    local _ghost_invariant_3 = string.lower(prefix)
    for i = 1, #items do
        out[i] = _ghost_invariant_3 .. items[i]
    end
    return out
end
'''}),
    ('while_floor', '''local function decrement(x)
    local n = 10
    while n > 0 do
        n = n - math.floor(x)
    end
    return n
end
''', [('decrement', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function decrement(x)
    local n = 10
    local _ghost_invariant_3 = math.floor(x)
    while n > 0 do
        n = n - _ghost_invariant_3
    end
    return n
end
'''}),
    ('numeric_for_ceil', '''local function steps(limit)
    local total = 0
    for i = 1, limit do
        total = total + math.ceil(limit)
    end
    return total
end
''', [('steps', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function steps(limit)
    local total = 0
    local _ghost_invariant_3 = math.ceil(limit)
    for i = 1, limit do
        total = total + _ghost_invariant_3
    end
    return total
end
'''}),
    ('generic_for_max', '''local function widest(a, b, rows)
    local best = 0
    for k, v in pairs(rows) do
        best = math.max(a, b) + v
    end
    return best
end
''', [('widest', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function widest(a, b, rows)
    local best = 0
    local _ghost_invariant_3 = math.max(a, b)
    for k, v in pairs(rows) do
        best = _ghost_invariant_3 + v
    end
    return best
end
'''}),
    ('repeat_reverse', '''local function rev(s)
    local n = 0
    repeat
        n = n + #string.reverse(s)
    until n > 3
    return n
end
''', [('rev', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function rev(s)
    local n = 0
    local _ghost_invariant_3 = string.reverse(s)
    repeat
        n = n + #_ghost_invariant_3
    until n > 3
    return n
end
'''}),
    ('top_module_upper', '''local s = "Hello"
local total = 0
for i = 1, 3 do
    total = total + string.upper(s)
end
''', [('module', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local s = "Hello"
local total = 0
local _ghost_invariant_3 = string.upper(s)
for i = 1, 3 do
    total = total + _ghost_invariant_3
end
'''}),
    ('if_block_sqrt', '''local function calc(x, flag)
    local r = 0
    if flag then
        local base = x
        for i = 1, 4 do
            r = r + math.sqrt(base)
        end
    end
    return r
end
''', [('calc', 5, 'invariant', ['invariant_5'])], {'invariant_5': '''local function calc(x, flag)
    local r = 0
    if flag then
        local base = x
        local _ghost_invariant_5 = math.sqrt(base)
        for i = 1, 4 do
            r = r + _ghost_invariant_5
        end
    end
    return r
end
'''}),
    ('method_abs', '''local obj = {}
function obj:run(n, step)
    local s = 0
    while n > 0 do
        s = s + math.abs(step)
        n = n - 1
    end
    return s
end
''', [('run', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''local obj = {}
function obj:run(n, step)
    local s = 0
    local _ghost_invariant_4 = math.abs(step)
    while n > 0 do
        s = s + _ghost_invariant_4
        n = n - 1
    end
    return s
end
'''}),
    ('anon_ceil', '''local f = function(x)
    local s = 0
    for i = 1, 3 do
        s = s + math.ceil(x)
    end
    return s
end
''', [('f', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local f = function(x)
    local s = 0
    local _ghost_invariant_3 = math.ceil(x)
    for i = 1, 3 do
        s = s + _ghost_invariant_3
    end
    return s
end
'''}),
    ('clamp_min', '''local function clamp(v, lo)
    local out = 0
    for i = 1, 4 do
        out = out + math.min(v, lo)
    end
    return out
end
''', [('clamp', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function clamp(v, lo)
    local out = 0
    local _ghost_invariant_3 = math.min(v, lo)
    for i = 1, 4 do
        out = out + _ghost_invariant_3
    end
    return out
end
'''}),
    ('const_tostring', '''local function label(x)
    local s <const> = x
    local n = 0
    for i = 1, 3 do
        n = n + #tostring(s)
    end
    return n
end
''', [('label', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''local function label(x)
    local s <const> = x
    local n = 0
    local _ghost_invariant_4 = tostring(s)
    for i = 1, 3 do
        n = n + #_ghost_invariant_4
    end
    return n
end
'''}),
    ('tonumber_base', '''local function parse(text)
    local total = 0
    for i = 1, 3 do
        total = total + (tonumber(text, 16) or 0)
    end
    return total
end
''', [('parse', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function parse(text)
    local total = 0
    local _ghost_invariant_3 = tonumber(text, 16)
    for i = 1, 3 do
        total = total + (_ghost_invariant_3 or 0)
    end
    return total
end
'''}),
    ('do_block_len', '''local function size(items, s)
    local total = 0
    do
        for i = 1, #items do
            total = total + string.len(s)
        end
    end
    return total
end
''', [('size', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''local function size(items, s)
    local total = 0
    do
        local _ghost_invariant_4 = string.len(s)
        for i = 1, #items do
            total = total + _ghost_invariant_4
        end
    end
    return total
end
'''}),
    ('long_strings', '''--[==[ end function while for ]==]
local s = [==[ end end ]==]
local weight = 0x1.8p3 + 1e2 + .5 + 0xFF
local function pick(n)
    local total = 0
    for i = 1, n do
        total = total + #string.len(s)
    end
    return total
end
''', [('pick', 6, 'invariant', ['invariant_6'])], {'invariant_6': '''--[==[ end function while for ]==]
local s = [==[ end end ]==]
local weight = 0x1.8p3 + 1e2 + .5 + 0xFF
local function pick(n)
    local total = 0
    local _ghost_invariant_6 = string.len(s)
    for i = 1, n do
        total = total + #_ghost_invariant_6
    end
    return total
end
'''}),
    ('nested_closure', '''local function scan(items, needle)
    local hits = 0
    for i = 1, #items do
        table.sort(items, function(a, b) return string.lower(needle) .. a < b end)
    end
    return hits
end
''', [('scan', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function scan(items, needle)
    local hits = 0
    local _ghost_invariant_3 = string.lower(needle)
    for i = 1, #items do
        table.sort(items, function(a, b) return _ghost_invariant_3 .. a < b end)
    end
    return hits
end
'''}),
    ('variadic_max', '''local function top3(a, b, c)
    local best = 0
    for i = 1, 2 do
        best = math.max(a, b, c)
    end
    return best
end
''', [('top3', 3, 'invariant', ['invariant_3'])], {'invariant_3': '''local function top3(a, b, c)
    local best = 0
    local _ghost_invariant_3 = math.max(a, b, c)
    for i = 1, 2 do
        best = _ghost_invariant_3
    end
    return best
end
'''}),
    ('table_fields_are_not_writes', '''local function pick(a)
    local t = {a = 1, b = 2}
    local n = 0
    for i = 1, 3 do
        n = n + math.min(a, 2)
    end
    return n, t
end
''', [('pick', 4, 'invariant', ['invariant_4'])], {'invariant_4': '''local function pick(a)
    local t = {a = 1, b = 2}
    local n = 0
    local _ghost_invariant_4 = math.min(a, 2)
    for i = 1, 3 do
        n = n + _ghost_invariant_4
    end
    return n, t
end
'''}),
    ('neg_dynamic_argument', '''local function join(a, b)
    local n = 0
    for i = 1, 3 do
        n = n + string.len(a .. b)
    end
    return n
end
''', [], {}),
    ('neg_written_in_loop', '''local function f(s)
    local n = 0
    for i = 1, 3 do
        n = n + string.len(s)
        s = "other"
    end
    return n
end
''', [], {}),
    ('neg_written_before_loop', '''local function f(s)
    local n = 0
    s = s .. "x"
    for i = 1, 3 do
        n = n + string.len(s)
    end
    return n
end
''', [], {}),
    ('neg_loop_variable', '''local function f(rows)
    local n = 0
    for k, v in pairs(rows) do
        n = n + string.len(k)
    end
    return n
end
''', [], {}),
    ('neg_passed_to_call', '''local function f(s)
    local n = 0
    for i = 1, 3 do
        n = n + string.len(s)
        print(s)
    end
    return n
end
''', [], {}),
    ('neg_shared_argument_between_calls', '''local function f(s)
    local n = 0
    for i = 1, 3 do
        n = n + #string.lower(s) + #string.upper(s)
    end
    return n
end
''', [], {}),
    ('neg_receiver_not_proved', '''local function f(s)
    local n = 0
    for i = 1, 3 do
        n = n + #(s:lower())
    end
    return n
end
''', [], {}),
    ('neg_file_defines_qualified_function', '''function math.floor(x)
    return x
end
local function f(n)
    local s = 0
    for i = 1, 3 do
        s = s + math.floor(n)
    end
    return s
end
''', [], {}),
    ('neg_file_defines_unqualified_function', '''function tostring(x)
    return x
end
local function f(n)
    local s = 0
    for i = 1, 3 do
        s = s + #tostring(n)
    end
    return s
end
''', [], {}),
    ('neg_local_shadows_library_table', '''local function f(s)
    local string = {}
    local n = 0
    for i = 1, 3 do
        n = n + string.len(s)
    end
    return n
end
''', [], {}),
    ('neg_member_write_to_library_table', '''local function f(n)
    local s = 0
    math.floor = nil
    for i = 1, 3 do
        s = s + math.floor(n)
    end
    return s
end
''', [], {}),
    ('neg_loop_header_only', '''local function f(s)
    local n = 0
    while string.len(s) > n do
        n = n + 1
    end
    return n
end
''', [], {}),
    ('neg_until_condition_only', '''local function f(s)
    local n = 0
    repeat
        n = n + 1
    until string.len(s) > n
    return n
end
''', [], {}),
    ('neg_empty_loop', '''local x = 1
for i = 1, 3 do
end
''', [], {}),
    ('neg_other_function_parameter', '''local function setup(s)
    return s
end
local function work()
    local n = 0
    for i = 1, 3 do
        n = n + string.len(s)
    end
    return n
end
''', [], {}),
    ('neg_multi_assign_writes', '''local function swap(a, b)
    local n = 0
    for i = 1, 3 do
        n = n + string.len(a)
        a, b = b, a
    end
    return n
end
''', [], {}),
    ('neg_table_field_argument', '''local function f(items)
    local n = 0
    for i = 1, 3 do
        n = n + string.len(items.s)
    end
    return n
end
''', [], {}),
    ('neg_already_hoisted_name', '''local function f(s)
    local n = 0
    local _ghost_invariant_4 = string.len(s)
    for i = 1, 3 do
        n = n + string.len(s)
    end
    return n
end
''', [], {}),
    ('neg_top_level_literal_without_stable_name', '''for i = 1, 3 do
    print(math.floor(2))
end
''', [], {}),
]


def toolchains():
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return None


def compiles_with_luac(sources):
    """sources: {file name: Lua source}. Returns None without luac in .toolchains."""
    root = toolchains()
    if root is None:
        return None
    hits = sorted(root.glob('lua*/lua-*/src/luac.exe')) + sorted(root.glob('lua*/**/luac.exe'))
    if not hits:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / (name + '.lua')).write_text(text, encoding='utf8', newline='')
        try:
            r = subprocess.run([str(hits[0]), '-p', *sorted(str(base / (n + '.lua')) for n in sources)],
                               capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


class Lua(unittest.TestCase):
    def test_pack_shape(self):
        self.assertEqual(lua.LANGUAGE, 'lua')
        self.assertEqual(lua.NAME, 'Lua')
        self.assertEqual(lua.EXTENSIONS, ('.lua',))
        self.assertEqual(lua.FAMILIES, ('invariant',))

    def test_sites_and_patches_match_hand_written_expectations(self):
        for name, src, want, patched in CASES:
            with self.subTest(name):
                sites = lua.discover(src)
                got = [(s.name, s.line, s.family, sorted(s.variants)) for s in sites]
                self.assertEqual(got, want)
                for variant, text in patched.items():
                    site = next(s for s in sites if variant in s.variants)
                    self.assertEqual(site.variants[variant], text)

    def test_patched_positive_sources_report_nothing_again(self):
        for name, src, want, patched in CASES:
            if not want:
                continue
            for variant, text in patched.items():
                with self.subTest(name=name, variant=variant):
                    self.assertEqual(lua.discover(text), [])

    def test_original_and_patched_fixtures_compile(self):
        sources = {}
        for k, (name, src, _, patched) in enumerate(CASES):
            sources['F%d' % k] = src
            for variant, text in patched.items():
                sources['F%d%s' % (k, variant.replace('_', ''))] = text
        result = compiles_with_luac(sources)
        if result is None:
            self.skipTest('no luac in .toolchains')
        self.assertTrue(result[0], result[1])

    def test_malformed_sources_raise_only_lexer_or_structure_errors(self):
        for src in ('local s = "open\n', "local c = 'open\n", '--[[ open\n', '--[==[ open\n',
                    'local s = [[ open\n', 'local s = [==[ open\n', 'local t = {1, 2\n',
                    'local t = {1, 2}}\n', 'function f() if x then\n', 'function f() end end\n',
                    'while x end\n', 'if x then\n', 'repeat x = 1\n',
                    'for i = 1, 3 do\n  x = 1\nuntil x\n', 'local x = 1\nend\n'):
            with self.subTest(src=src), self.assertRaises((LexError, StructureError)):
                lua.discover(src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
