import sys,unittest,tempfile,ast
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))

class Autonomy(unittest.TestCase):
    def setUp(self):
        import invent as inv
        self.m=inv

    def test_source_is_data(self):
        src='raise RuntimeError()\ndef unknown(needle):\n    return needle in ["x","y","z","w"]\n'
        sites=self.m.find(src)
        self.assertEqual(len(sites),1)
        self.assertEqual(sites[0]['owner'],'unknown')
        self.assertTrue(sites[0]['whole_return'])
        self.assertEqual(self.m.literals('def test_foo():\n    assert unknown("x") is True')[0]['unknown'][0],['x'])
    def test_no_dynamic_rhs_or_repeated_impure_expr(self):
        for expr in ['v in ("a",dynamic,"c","d")','foo() in ("a","b","c","d")','v in (1,2,3,4)','v in {"a","b","c","d"}']:
            self.assertFalse(self.m.find('def f(v):return '+expr))
    def test_counterexample(self):
        site=self.m.find('def f(x):return x in ("K","D","B","e")')[0]
        funcs=self.m.build(site)
        for bad in ([],{},set()):
            self.assertFalse(funcs['stock'](bad))
            self.assertFalse(funcs['guard'](bad))
        with self.assertRaises(TypeError):funcs['naive']([])
    def test_derived_patch_preserves_unicode_and_negation(self):
        src='def f(x):return "ё" if x not in ("K","D","B","é") else "x"\n'
        site=self.m.find(src)[0];ns={};exec(self.m.rewrite(src,site,'guard'),ns)
        for x,out in [('é','x'),(['K'],'ё'),('other','ё'),('B','x')]:self.assertEqual(ns['f'](x),out)
    def test_type_shadow(self):
        for p in ['type = other\n','from vendor import str\n','import foo as type\n']:
            self.assertFalse(self.m.find(p+'def f(x):return x in ("a","b","c","d")'))
    def test_public_headers_only(self):
        old=self.m.panel
        try:
            self.m.panel=lambda p:[('item',b'Name: paper\nRequires-Dist: demo[x]>=2\n\nName: not-a-dep')]
            self.assertEqual(self.m.names_by_project(None),{'item':['paper','demo']})
        finally:self.m.panel=old
    def test_inputs_distinct(self):
        a,b=self.m.split_names(['x'+str(i) for i in range(100)])
        self.assertEqual((len(a),len(b)),(40,60));self.assertFalse(set(a)&set(b))
    def test_new_tests_are_not_silently_called_upstream(self):
        hints,strings=self.m.literals('def test_x():\n    assert other("z")\n    unknown(some_function())')
        self.assertNotIn('unknown',hints)
        self.assertIn('z',strings)
    def test_coverage_veto_overrides_speed(self):
        from verify import review_decision
        support={'heldout_hits':0,'heldout_misses':172,'usable_direct_hints':0}
        self.assertEqual(review_decision('kernel_only',support),'abstain_support')
        support.update(heldout_hits=20,heldout_misses=152,usable_direct_hints=2)
        self.assertEqual(review_decision('reject',support),'abstain_timing')
        self.assertEqual(review_decision('conditional',support),'abstain_timing')
        self.assertEqual(review_decision('kernel_only',support),'manual_review_only')
    def test_speed_gate(self):
        self.assertTrue(self.m.eligible([{'real':.73,'hits':.89,'misses':.60}]*3))
        self.assertFalse(self.m.eligible([{'real':.73,'hits':1.2,'misses':.6}]*3))
        self.assertFalse(self.m.eligible([{'real':.73,'hits':.8,'misses':.8}]*2))

if __name__=='__main__':unittest.main(verbosity=2)
