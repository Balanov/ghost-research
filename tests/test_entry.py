"""Run the public console as a user would, never import the scanned project."""
from pathlib import Path
import unittest,sys,subprocess,tempfile,json
ROOT=Path(__file__).resolve().parents[1]

def cli(*args):
    return subprocess.run([sys.executable,'-I','-B',str(ROOT/'ghost.py'),*map(str,args)],capture_output=True,timeout=35)

class Console(unittest.TestCase):
    def test_untrusted_code_never_runs_or_changes(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as base:
            root=Path(base);src=root/'src';src.mkdir();out=root/'out'
            tricky=src/'model.py'
            example='''import re
raise RuntimeError("Never execute me")
def squash(x):
    return re.sub("x+", "x", x)
'''
            tricky.write_bytes(example.encode());(src/'syntax.py').write_bytes(b'def broken(')
            res=cli('scan',src,out)
            self.assertEqual(res.returncode,0,res.stderr)
            self.assertEqual(tricky.read_bytes(),example.encode())
            info=json.loads((out/'summary.json').read_text('utf8'))
            self.assertEqual((info['sites'],info['parse_errors'],info['previews']),(1,1,1))
            rows=json.loads((out/'sites.json').read_text('utf8'))
            self.assertEqual(rows[0]['status'],'needs_workload')
            self.assertIn('re.compile', (out/rows[0]['unverified_preview']).read_text('utf8'))
            self.assertNotEqual(cli('scan',src,src/'unsafe').returncode,0)
            self.assertFalse((src/'unsafe').exists())
            self.assertNotEqual(cli('scan',src,out).returncode,0)

    def test_same_output_can_hide_a_lost_write(self):
        """A real scan and a synthetic counterexample, separate from Inflection."""
        import difflib
        before = '''def collect(token, events):
    out = []
    for event in events:
        out.append(token.strip())
    return out
'''
        after = '''def collect(token, events):
    out = []
    _ghost_invariant_3 = token.strip()
    for event in events:
        out.append(_ghost_invariant_3)
    return out
'''
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
            folder = Path(tmp)
            source = folder/'src'; source.mkdir()
            (source/'notify.py').write_bytes(before.encode())
            report = folder/'report'
            res = cli('scan', source, report)
            self.assertEqual(res.returncode, 0, res.stderr)
            entry, = json.loads((report/'sites.json').read_bytes())
            self.assertEqual(entry['status'], 'needs_workload')
            # Only run the two test literals above, never a diff or arbitrary project code.
            expected = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                                    'a/notify.py', 'b/notify.py'))
            self.assertEqual((report/entry['unverified_preview']).read_bytes(), expected.encode())
            marker = folder/'marker'
            writes = []
            calls = []
            def counted(fn):
                from functools import wraps
                @wraps(fn)
                def wrapper(*args):
                    calls.append(fn.__name__)
                    return fn(*args)
                return wrapper

            class Token(str):
                @counted
                def strip(self):
                    marker.write_bytes(b'ready')
                    writes.append(marker.read_bytes())
                    return super().strip()

            def run_literal(program):
                writes.clear()
                calls.clear()
                scope = {'__builtins__': {}}
                exec(program, scope)
                result = scope['collect'](Token(' ok '), [1, 2])
                return result, marker.read_bytes(), len(writes), list(calls)

            first, second = run_literal(before), run_literal(after)
            self.assertEqual(first[:2], second[:2])
            self.assertEqual((first[2],second[2]), (2,1))
            self.assertEqual(first[3], ['strip','strip'])
            self.assertEqual(second[3], ['strip'])
            self.assertIn(b'side effects', res.stdout)

    def test_empty_scan_is_not_an_approval(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as base:
            src=Path(base)/'src';src.mkdir();(src/'f.py').write_bytes(b'a = 1')
            res=cli('scan',src,Path(base)/'out')
            self.assertEqual(res.returncode,0,res.stderr)
            self.assertIn(b'No candidates',res.stdout)

    def test_audit_both_cycles(self):
        result=cli('verify')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.count(b'ec2_json'),2)

if __name__=='__main__':unittest.main(verbosity=2)
