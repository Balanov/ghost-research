"""Behavioral tests for the GHOST transfer pilot. Run with python test_ghost.py."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


class Lookup(unittest.TestCase):
    def setUp(self):
        import ghost
        self.g = ghost

    def test_duplicates_keep_first_even_after_switch(self):
        rows = [('a', 3), ('a', 7), ('b', 6)]
        keys = ['x'] * 7 + ['b', 'a', 'a', 'x']
        for fn in self.g.METHODS.values():
            self.assertEqual(fn(rows, keys), [None] * 7 + [('b', 6), ('a', 3), ('a', 3), None])
            self.assertIs(fn(rows, keys)[8], rows[0])

    def test_empty_inputs_are_not_matches(self):
        for fn in self.g.METHODS.values():
            self.assertEqual(fn([], ['']), [None])
            self.assertEqual(fn([('', 77)], []), [])
            self.assertEqual(fn([('', 77)], ['0', '']), [None, ('', 77)])

    def test_random_against_independent_reference(self):
        rng = random.Random(20261220)
        pool = ['a', '', 'A', 'ёж', '3', 'a/b', 'é', 'é']
        for _ in range(1000):
            rows = [(rng.choice(pool), j) for j in range(rng.randrange(30))]
            keys = rng.choices(pool + ['miss'], k=rng.randrange(60))
            ref = [next((r for r in rows if r[0] == k), None) for k in keys]
            for fn in self.g.METHODS.values():
                self.assertEqual(fn(rows, keys), ref)

    def test_scope_and_result_are_checked(self):
        detect = self.g.sites
        self.assertEqual(detect('for q in queries:\n    t = next((r for r in rows if r[0] == q), None)'), [(2, True)])
        self.assertEqual(detect('x = [next((r for r in rows if q == r.name), 0) for q in keys]'), [(1, True)])
        self.assertEqual(detect('for q in keys:\n    def f(): return next((r for r in rows if q == r.name), None)'), [(2, False)])
        self.assertEqual(detect('next((r for r in rows if r.x == k), 42)'), [(1, False)])
        self.assertEqual(detect('for q in seq: next((r.x for r in rows if r.x == q), None)'), [(1, False)])
        self.assertEqual(detect('next((v for v in rows if f(v)), 0)'), [])
        self.assertEqual(detect('next(v for v in rows if v.x == a)'), [])

    def test_ignore_nested_vendor_record(self):
        from collect import root_record
        root = 'project-1.dist-info/RECORD'
        self.assertEqual(root_record(['vendor/other-1.dist-info/RECORD', root]), root)
        with self.assertRaises(ValueError):
            root_record(['other.dist-info/RECORD', root])

    def test_mismatches_fail_closed(self):
        with self.assertRaises(ValueError):
            self.g.check([('x', 2)], ['x'], [None])

    def test_fixed_size_controls_have_opposite_scan_lengths(self):
        c = self.g.cases({})
        self.assertEqual(len(c), 2)
        for case, expected in [('first', 0), ('last', 1023)]:
            rows, keys = c[('control', case)]
            self.assertEqual(len(rows), 1024)
            self.assertEqual(len(keys), 128)
            self.assertEqual({r[1] for r in self.g.scan(rows, keys)}, {expected})

    def test_swap_changes_only_two_row_positions(self):
        from swap import fixtures
        a, b, keys = fixtures()
        self.assertEqual([i for i, (x, y) in enumerate(zip(a,b)) if x != y], [1, 1023])
        self.assertEqual(self.g.scan(a, keys), self.g.scan(b, keys))
        self.assertEqual(keys[:32], ['0000'] * 32)
        self.assertEqual(keys[32:], ['0001'] * 96)
        self.assertEqual(a[1][0], '0001')
        self.assertEqual(b[-1][0], '0001')

    def test_paired_not_ratio_of_medians(self):
        from analyze import paired
        self.assertAlmostEqual(paired([10, 1, 90], [10, 10, 100]), 0.9)
        with self.assertRaises(ValueError):
            paired([1], [2, 3])


if __name__ == '__main__':
    unittest.main(verbosity=2)
