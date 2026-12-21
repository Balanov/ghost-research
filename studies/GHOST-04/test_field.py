"""Tests for the evidence reader, based on hand-computed pairs."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

class Field(unittest.TestCase):
    def test_can_recheck_without_importing_target(self):
        self.assertTrue((Path(__file__).parent/'audit.py').is_file(), 'missing stand-alone evidence reader')

    def test_pair_ratio_not_ratio_of_medians(self):
        from audit import metrics
        rows = [dict(base_ns=a, patch_ns=b) for a,b in [(100,50),(1000,800),(10000,600)]]
        self.assertAlmostEqual(metrics(rows)['saved'], 50.)
        self.assertEqual(metrics(rows)['wins'], 3)
        self.assertEqual(metrics(rows)['delta_ms'], .0002)

    def test_one_failed_process_blocks_result(self):
        from audit import verdict
        self.assertEqual(verdict([6,7,4.99]), 'inconclusive')
        self.assertEqual(verdict([5,5,5]), 'pass')
        self.assertEqual(verdict([-11,-5,-7]), 'slower')
        with self.assertRaises(ValueError): verdict([11,12])

    def test_coverage_and_parity(self):
        from audit import validate_block
        a=[dict(pair=str(i+1),first=('base' if i%2==0 else 'patch'),base_ns='100',patch_ns='93',base_sha='a'*64,patch_sha='a'*64) for i in range(20)]
        validate_block(a)
        for bad in [a[:-1],a[:-1]+[a[0]], [dict(x, first='base') for x in a], [dict(x, patch_sha='b'*64) for x in a], [dict(x,base_ns='0') for x in a]]:
            with self.assertRaises(ValueError):validate_block(bad)

    def test_incomplete_receipts_cannot_validate_a_run(self):
        import json, shutil, tempfile
        from audit import audit, read, sha
        study = Path(__file__).resolve().parent
        for missing in ('tests', 'scanner', 'errors', 'license'):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory(dir=study.parent) as temp:
                run = Path(temp) / 'trial'
                shutil.copytree(study / 'evidence', run)
                manifest = read(run / 'integrity.json')
                if missing == 'license':
                    del manifest['Inflection-LICENSE.txt']
                else:
                    name = {'tests':'tests.json', 'scanner':'context.json',
                            'errors':'scan/errors.json'}[missing]
                    data = read(run / name)
                    if missing == 'tests':
                        for record in data.values():
                            record.update(passed=1, summary='1 passed in 0.01s')
                    elif missing == 'scanner':
                        data['scanner'] = {}
                    else:
                        data.append(['setup.py', 'SyntaxError'])
                    (run / name).write_bytes(json.dumps(data).encode())
                    manifest[name] = sha((run / name).read_bytes())
                (run / 'integrity.json').write_bytes(json.dumps(manifest).encode())
                with self.assertRaises(ValueError):
                    audit(run)

    def test_decorator_observes_both_calls_with_equal_arguments(self):
        from count_calls import observe_twice
        seen = []
        def normalize(name):
            seen.append(name)
            return 'instance_id'
        self.assertEqual(observe_twice(normalize), 2)
        self.assertEqual(seen, ['InstanceId','InstanceId'])

    def test_pattern_lookup_is_not_compilation_or_substitution(self):
        import re
        from count_calls import trace
        pattern = 'x{1,17}'
        compiled = re.compile(pattern)
        words = ['x', 'foo', 'xx']
        old, before = trace(lambda w: re.sub(pattern, 'y', w), words)
        new, after = trace(lambda w: compiled.sub('y', w), words)
        self.assertEqual(old, ['y', 'foo', 'y'])
        self.assertEqual(old, new)
        self.assertEqual(before, {'re.sub':3, 're._compile':3, 're._compiler.compile':0, 'Pattern.sub':3})
        self.assertEqual(after, {'re.sub':0, 're._compile':0, 're._compiler.compile':0, 'Pattern.sub':3})

    def test_real_member_order_and_duplicates(self):
        from field import members, pipeline
        src=b'{"shapes":{"S":{"type":"string"},"A":{"type":"structure","members":{"KeyA":{},"KeyB":{}}},"B":{"type":"structure","members":{"KeyA":{}}}}}'
        self.assertEqual(members(src),['KeyA','KeyB','KeyA'])
        self.assertEqual(pipeline(src,str.lower),b'["keya","keyb","keya"]')

if __name__=='__main__':unittest.main(verbosity=2)
