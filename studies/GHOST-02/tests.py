"""Independent behavioral tests. Only literal fixtures below are executed here."""
import sys, tempfile, unittest, random, re
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))

EXAMPLE='''def convert(keys):
    def make(word):
        return word.lower(), word.upper()
    return dict(map(make, map(str, keys)))
'''
REGEX='''import re

def labels(value):
    return re.sub(' +', '-', value.strip())
'''

class Discovery(unittest.TestCase):
    def test_blind_nested_map_renamed(self):
        from ghostlab.miner import discover
        s=EXAMPLE.replace('convert','compact').replace('make','handle')
        matches=discover(s)
        self.assertIn(('compact','map'),[(m.name,m.family) for m in matches])
        self.assertTrue({'cache_raw','cache_normalized','unique_first'}.issubset(matches[0].variants))
        for proposal in matches[0].variants.values():
            ns={};exec(proposal,ns)
            self.assertEqual(ns['compact'](['Hello','hello','Hello']),{'hello':'HELLO'})

    def test_regex_correct_and_diff(self):
        from ghostlab.miner import discover,patch
        task=discover(REGEX)[0]
        for s in task.variants.values():
            d=patch('under/test.py',REGEX,s)
            self.assertIn('--- a/under/test.py',d);self.assertIn('+++ b/under/test.py',d)
            env={};exec(s,env);self.assertEqual(env['labels']('  A  b '),'A-b')

    def test_hoist_and_mutation_abstain(self):
        from ghostlab.miner import discover
        f='def a(s,keys):\n    for k in keys:\n        if s.lower()==k:return k\n'
        self.assertIn('loop',[s.family for s in discover(f)])
        self.assertFalse(discover(f.replace('if s.lower()', 's=k\n        if s.lower()')))

    def test_unrelated_code_refused(self):
        from ghostlab.miner import discover
        for source in ['def f(a):return a+1',REGEX.replace("' +'",'value'), REGEX.replace('import re',''),REGEX.replace('(value):','(value,re):')]:
            self.assertEqual(discover(source),[])

    def test_static_scan_skips_shadowed_regex(self):
        from ghostlab.miner import scan
        from ghostlab.sources import local_units
        with tempfile.TemporaryDirectory(dir=BASE) as d:
            path=Path(d);project=path/'sample';project.mkdir()
            (project/'case.py').write_text(REGEX.replace('import re','import re\nfrom vendor import re'),encoding='utf8')
            counts,items=scan('sample',local_units(project),path/'audit',{},3)
            self.assertEqual(counts['sites'],0)
            self.assertEqual(counts['previews'],0)

    def test_scan_never_imports_target(self):
        from ghostlab.miner import scan
        from ghostlab.sources import local_units
        with tempfile.TemporaryDirectory(dir=BASE) as d:
            root=Path(d); src=root/'demo';src.mkdir()
            target=src/'example.py';target.write_text('raise RuntimeError()\n'+REGEX,encoding='utf8')
            (src/'invalid.py').write_text('def x(:',encoding='utf8')
            original=target.read_bytes()
            counts,items=scan('sample',local_units(src),root/'audit',{},4)
            self.assertEqual(counts['parsed'],1);self.assertEqual(counts['parse_errors'],1)
            self.assertEqual(len(items),1);self.assertEqual(target.read_bytes(),original)
            self.assertEqual(items[0]['status'],'needs_workload')

class Selection(unittest.TestCase):
    def test_learns_from_measured_rewards(self):
        from ghostlab.learner import choose
        for best in ('x','y'):
            pick,trace=choose(['x','y'],lambda name,i:0.45 if name==best else 1.40,80)
            self.assertEqual(pick,best)
            self.assertGreater(sum(row['action']==best for row in trace),40)
        self.assertIsNone(choose(['a'],lambda n,i:1.12,15)[0])

    def test_rejects_regression_and_memory(self):
        from ghostlab.learner import decide
        ok=[(.5,1.01)]*12
        self.assertEqual(decide(ok),[])
        self.assertIn('regressions',decide(ok[:9]+[(1.3,1)]*3))
        self.assertIn('memory',decide([(.7,1.4)]*12))
        self.assertIn('speed',decide([(.96,.5)]*12))
        self.assertTrue(decide([]))

    def test_reject_wrong_before_timing(self):
        from ghostlab.runner import difference
        self.assertIsNotNone(difference(lambda v:v,lambda v:v+1,[1,2,3]))
        self.assertIsNone(difference(lambda v:v,lambda v:v,[0,1,2]))
        self.assertIsNotNone(difference(lambda v:0,lambda v:False,[1]))
        self.assertIsNotNone(difference(lambda v:1,lambda v:1/0,[3]))

if __name__=='__main__':unittest.main(verbosity=2)
