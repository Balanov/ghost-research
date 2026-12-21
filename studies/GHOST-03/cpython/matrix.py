"""Reproduce GHOST-02's test matrix and probe wheel lifetime without modifying Python."""
from pathlib import Path
import argparse, csv, gc, hashlib, importlib.util, io, json, os, platform, subprocess, sys, tarfile, tempfile, unittest, zipfile
from importlib import metadata as md
from importlib.metadata import _adapters as stock

HERE=Path(__file__).resolve().parent
SRC='56662f9aa410e0477977b21dcda5f81884e5e0083c915e7259d2f4ccde4fb1a8'
DIFF='02478851d91fa09037b65ac294a02e45a8aef580c601caf9a7d98ba80587dd22'
FILE='Lib/importlib/metadata/_adapters.py'
SUITES=('test_api','test_main','test_zip')
WHEEL='example-21.12-py3-none-any.whl'
PREFIX='test.test_importlib.metadata.'

def check(b,msg):
    if not b:raise RuntimeError(msg)

def sha(b):return hashlib.sha256(b).hexdigest()

def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')

def probe(f):
    # Probe only a disposable fixture after tests; preserve its contents.
    alt=f.with_name('temporary-rename.whl')
    try:f.rename(alt)
    except OSError as e:return dict(available=False,errno=e.errno,winerror=getattr(e,'winerror',None))
    alt.rename(f)
    return dict(available=True)

def snapshot(path):
    # Retain no reference to the archive after this function returns.
    found=[];handles=0
    for x in gc.get_objects():
        if type(x) is md.FastPath and Path(x.root)==path:
            z=getattr(getattr(x,'joinpath',None),'__self__',None)
            owner=getattr(z,'root',None)
            if isinstance(owner,zipfile.ZipFile):
                found.append(dict(via='FastPath.joinpath.__self__.root',kind=type(owner).__name__,
                    same_file=Path(owner.filename)==path,open=bool(owner.fp and not owner.fp.closed)))
        if issubclass(type(x),zipfile.ZipFile) and getattr(x,'filename',None) and Path(x.filename)==path and x.fp and not x.fp.closed:
            handles+=1
    return dict(rename=probe(path),fastpath_owners=found,open_zip_objects=handles,
                lru_entries=md.FastPath.__new__.cache_info().currsize,in_sys_path=str(path) in sys.path)

class Evidence(unittest.TextTestResult):
    def __init__(self,*a,**k):
        super().__init__(*a,**k);self.log={};self.current=None
    def startTest(self,t):
        super().startTest(t);self.current=t.id();self.log[self.current]=dict(outcome='started',json_calls=0)
    def stopTest(self,t):self.current=None;super().stopTest(t)
    def addSuccess(self,t):super().addSuccess(t);self.log[t.id()]['outcome']='pass'
    def addSkip(self,t,reason):super().addSkip(t,reason);self.log[t.id()].update(outcome='skip',reason=reason)
    def addFailure(self,t,err):super().addFailure(t,err);self.log[t.id()]['outcome']='fail'
    def addError(self,t,err):super().addError(t,err);self.log.setdefault(t.id(),dict(json_calls=0))['outcome']='error'


def run(lib,variant,case):
    tmp=Path.cwd();tempfile.tempdir=str(tmp);sys.path.append(str(lib))
    wheel=lib/'test/test_importlib/metadata/data'/WHEEL
    module=stock
    if variant!='stock':
        spec=importlib.util.spec_from_file_location('importlib.metadata._adapters',lib.parent/FILE)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        sys.modules['importlib.metadata._adapters']=module;md._adapters=module
    msg=md.Distribution._assemble_message('Name: check\nClassifier: A\nClassifier: B\nClassifier: C\n')
    check(type(msg) is module.Message,'Unexpected adapter')
    calls=[];method=msg.get_all
    def counted(key,*a):calls.append(key);return method(key,*a)
    msg.get_all=counted
    check(msg.json['classifier']==['A','B','C'],'Output mismatch')
    check(len(calls)=={'patched':1,'grouped':0,'stock':3}[variant],'Variant check failed')
    result=dict(case=case,variant=variant,version=platform.python_version(),build=sys.version.split('[')[0],
        adapter='isolated patched source' if module is not stock else 'stock embedded library',canary_calls=len(calls),
        before=snapshot(wheel))
    if case=='isolate':
        sys.path.insert(0,str(wheel))
        try:check(md.version('example')=='21.12','Wrong wheel')
        finally:sys.path.pop(0)
        result['after']=snapshot(wheel);gc.collect();result['after_gc']=snapshot(wheel)
        md.MetadataPathFinder.invalidate_caches();gc.collect();result['after_invalidation_and_gc']=snapshot(wheel)
    else:
        modules=SUITES if case=='all' else (case,)
        suite=unittest.defaultTestLoader.loadTestsFromNames([PREFIX+x for x in modules])
        known=module.Message.json.fget.__code__;stream=io.StringIO();received=[]
        def factory(*a,**k):
            res=Evidence(*a,**k);received.append(res);return res
        def observe(frame,event,arg):
            if event=='call' and frame.f_code is known and received:
                log=received[0]
                if log.current:log.log[log.current]['json_calls']+=1
        sys.setprofile(observe)
        try:res=unittest.TextTestRunner(stream=stream,verbosity=1,resultclass=factory).run(suite)
        finally:sys.setprofile(None)
        result.update(tests=res.testsRun,passed=sum(v['outcome']=='pass' for v in res.log.values()),
           errors=len(res.errors),failures=len(res.failures),skips=len(res.skipped),ok=res.wasSuccessful(),
           methods=res.log,after=snapshot(wheel))
        if not res.wasSuccessful():print(stream.getvalue(),file=sys.stderr)
        gc.collect();result['after_gc']=snapshot(wheel)
    save(tmp/'out.json',result)
    if not result.get('ok',True):raise SystemExit(1)


def matrix(src,dest,include_grouped=False):
    variants=['stock','patched']
    if include_grouped:variants.append('grouped')
    check(sha(src.read_bytes())==SRC,'Source hash mismatch')
    delta=(HERE/'GHOST-02.diff').read_bytes();check(sha(delta)==DIFF,'Different diff')
    dest.mkdir(exist_ok=False,parents=True);results=[];summary=[]
    # Never delete a live wheel inside a worker. The parent owns every directory.
    with tempfile.TemporaryDirectory(dir=Path.cwd(),prefix='g3') as d:
        root=Path(d).resolve();top=root/'Python-3.15.3';lib=top/'Lib';wheel=lib/'test/test_importlib/metadata/data'/WHEEL
        with tarfile.open(src,'r:xz') as tf:
            tf.extractall(root,members=[m for m in tf if m.isreg() and (m.name.startswith('Python-3.15.3/Lib/test/') or m.name=='Python-3.15.3/'+FILE)],filter='data')
        wh=sha(wheel.read_bytes()); pristine=(top/FILE).read_bytes()
        for variant in variants:
            (top/FILE).write_bytes(pristine)
            if variant=='grouped':
                delta=(HERE/'GHOST-03.diff').read_bytes()
                check(sha(delta)=='f813d861453a8c8afba50226c7a31b6f2d34305ea33bc6b8b8ee91c3623395a3','Wrong grouping diff')
            if variant!='stock':subprocess.run(['git','apply','--no-index','--whitespace=nowarn','-'],input=delta,cwd=top,timeout=20,check=True)
            for name in (*SUITES,'all','isolate'):
                with tempfile.TemporaryDirectory(dir=root) as scratch:
                    cmd=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'worker',str(lib),variant,name]
                    child=subprocess.run(cmd,cwd=scratch,timeout=120,capture_output=True)
                    if child.returncode:print(child.stderr.decode(errors='replace')[-1800:]);child.check_returncode()
                    row=json.loads((Path(scratch)/'out.json').read_text('utf8'))
                row.update(exit_code=child.returncode,after_exit=probe(wheel),source_sha256=sha((top/FILE).read_bytes()))
                check(row['after_exit']['available'] and sha(wheel.read_bytes())==wh,'Fixture not released')
                save(dest/(variant+'-'+name+'.json'),row);results.append(row)
                if name!='isolate':
                    summary.append(dict(variant=variant,module=name,total=row['tests'],passed=row['passed'],skipped=row['skips'],failures=row['failures'],errors=row['errors'],
                        json_tests=sum(v['json_calls']>0 for v in row['methods'].values()),exit=child.returncode,after_exit_rename=True))
                    print(summary[-1],flush=True)
                else:print(variant,'cache control',row['after_gc'],row['after_invalidation_and_gc'],flush=True)
    check(not root.exists(),'Cleanup failed')
    indexed={(r['variant'],r['case']):r for r in results}
    for variant in variants:
        together=indexed[variant,'all']['methods']
        separate={n:v for case in SUITES for n,v in indexed[variant,case]['methods'].items()}
        check(separate==together and together==indexed['stock','all']['methods'],'Different outcomes or coverage')
    with (dest/'matrix.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,list(summary[0]),lineterminator='\n');writer.writeheader();writer.writerows(summary)
    save(dest/'receipt.json',dict(variants=variants,grouped_sha256=sha(delta) if include_grouped else None,cleanup=True,source_sha256=SRC,diff_sha256=DIFF,fixture_sha256=wh,all_outcomes_equal=True,system=platform.system(),version=platform.python_version()))
    print('All per-test outcomes matched; directory gone:',not root.exists())

if __name__=='__main__':
    check(sys.version_info[:4]==(3,15,3,'final'),'Requires CPython 3.15.3 final')
    if len(sys.argv)==5 and sys.argv[1]=='worker':run(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('destination',type=Path)
        p.add_argument('--third',action='store_true')
        a=p.parse_args();matrix(a.source.resolve(),a.destination.resolve(),a.third)
