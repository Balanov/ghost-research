"""Generate an experimental diff from the pinned original. No system module is changed."""
import difflib,subprocess,sys,tarfile,tempfile,importlib.util,unittest,json,io
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import matrix,contract

NEW='''        # Linear grouping for plain metadata. Keep the old path for subclasses,
        # custom policies, and non-text fields. Replay normalized assignments
        # in input order: X-Y and X_Y are different names sharing an output key.
        if type(self) is Message and self.policy is email.policy.compat32:
            grouped = {}
            result = {}
            for raw_name, raw_value in self.items():
                if type(raw_name) is not str or type(raw_value) is not str:
                    break
                name = raw_name.lower()
                if name in self.multiple_use_keys:
                    if name not in grouped:
                        grouped[name] = []
                    grouped[name].append(raw_value)
                elif name not in grouped:
                    grouped[name] = (
                        re.split(r'\\s+', raw_value) if name == 'keywords' else raw_value
                    )
                result[name.replace('-', '_')] = grouped[name]
            else:
                return result

'''

def base(src):
    matrix.check(matrix.sha(src.read_bytes())==matrix.SRC,'Unexpected CPython source')
    with tarfile.open(src,'r:xz') as tf:return tf.extractfile('Python-3.15.3/'+matrix.FILE).read()

def delta(data):
    old=data.decode('utf8');at='        def transform(key):'
    matrix.check(old.count(at)==1,'Different adapter implementation')
    new=old.replace(at,NEW+at)
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+matrix.FILE,tofile='b/'+matrix.FILE)).encode()

def patched(data,tmp,variant):
    path=tmp/matrix.FILE;path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(data)
    if variant=='cached':
        patch=(HERE/'GHOST-02.diff').read_bytes();matrix.check(matrix.sha(patch)==matrix.DIFF,'Wrong cache diff')
    else:
        patch=delta(data);matrix.check(patch==(HERE/'GHOST-03.diff').read_bytes(),'Inconsistent diff')
    subprocess.run(['git','apply','--no-index','--whitespace=nowarn','-'],input=patch,check=True,cwd=tmp,timeout=12)
    spec=importlib.util.spec_from_file_location('importlib.metadata._adapters',path)
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj)
    return obj

if __name__=='__main__':
    data=base(Path(sys.argv[1]));change=delta(data)
    if '--init' in sys.argv:
        with (HERE/'GHOST-03.diff').open('xb') as f:f.write(change)
    print('New diff SHA256',matrix.sha(change))
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as t:
        contract.CANDIDATE=patched(data,Path(t),'grouped')
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(contract.Semantics)
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():raise SystemExit(1)
