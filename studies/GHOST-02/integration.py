"""Post-selection CPython integration check. All changes are process-local."""
import argparse,csv,hashlib,importlib.util,io,json,os,random,shutil,statistics as st,subprocess,sys,tarfile,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ghostlab.sources import PYHASH,load,save,sha
from ghostlab.workloads import read_inputs,encode,boundaries
from ghostlab.miner import discover,patch
from ghostlab.runner import wall,loops,writecsv
import importlib.metadata as md
from importlib.metadata import _adapters as original


def switch(mod):
    sys.modules['importlib.metadata._adapters']=mod
    md._adapters=mod


def stage(folder,tmp,test,selection):
    src=folder/'sources'/'Python-3.15.3.tar.xz'
    if sha(src.read_bytes())!=PYHASH:raise ValueError('source mismatch')
    rel='Lib/importlib/metadata/_adapters.py';prefix='Python-3.15.3/'
    with tarfile.open(src,'r:xz') as arc:
        files=[t for t in arc if t.isreg() and (t.name==prefix+rel or (test and t.name.startswith(prefix+'Lib/test/')))]
        arc.extractall(tmp,members=files,filter='data')
    tree=tmp/'Python-3.15.3';path=tree/rel;data=path.read_text('utf8')
    target,=[s for s in discover(data) if s.name=='json' and s.family=='map']
    chosen=load(selection/'selection.json')['winner']
    replacement=target.variants[chosen]
    diff=patch(rel,data,replacement)
    if diff!=(selection/'review_candidate.diff').read_text('utf8'):raise ValueError('Unexpected diff: refusing to execute')
    if not shutil.which('git'):raise RuntimeError('Integration check requires git apply')
    subprocess.run(['git','apply','--no-index','--whitespace=nowarn','-'],input=diff.encode(),cwd=tree,timeout=20,check=True)
    if path.read_text('utf8')!=replacement:raise RuntimeError('Patched bytes changed')
    spec=importlib.util.spec_from_file_location('importlib.metadata._adapters',path)
    alt=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(alt)
    return alt,tree/'Lib'


def suite(lib,variant,mod):
    sys.path.append(str(lib));switch(mod)
    if type(md.Distribution._assemble_message('Name: sample\n')) is not mod.Message:raise ValueError('Adapter not active')
    names=['test.test_importlib.metadata.test_'+suffix for suffix in ('api','main','zip')]
    tests=unittest.defaultTestLoader.loadTestsFromNames(names)
    buff=io.StringIO();res=unittest.TextTestRunner(stream=buff,verbosity=1).run(tests)
    info=dict(variant=variant,tests=res.testsRun,failed=[t.id() for t,_ in res.failures],errors=[t.id() for t,_ in res.errors],
              skipped=[(t.id(),why) for t,why in res.skipped],ok=res.wasSuccessful(),modules=names)
    print(variant,res.testsRun,'skips',len(res.skipped),'failures',len(res.failures),'errors',len(res.errors),flush=True)
    if not res.wasSuccessful():print(buff.getvalue()[-2000:])
    return info


def convert(dist):return encode(dist.metadata.json)


def timed(folder,tmp,alt,seed,dest):
    # Reuse local, already-open directory descriptors, not message objects. Each
    # call performs PathDistribution.read_text and the full metadata conversion.
    src=read_inputs(folder); ds=[];checks=[]
    for i,(group,name,raw) in enumerate(src):
        p=tmp/(str(i)+'.dist-info');p.mkdir();(p/'METADATA').write_bytes(raw)
        dist=md.PathDistribution(p)
        switch(original);expected=convert(dist)
        switch(alt)
        if type(dist.metadata) is not alt.Message or convert(dist)!=expected:raise ValueError('Byte mismatch: '+name)
        ds.append((group,name,dist));checks.append(dict(release=name,sha256=sha(expected)))
    for sample in boundaries('metadata'):
        text=sample.decode('utf8');switch(original);ref=encode(md.Distribution._assemble_message(text).json)
        switch(alt)
        if encode(md.Distribution._assemble_message(text).json)!=ref:raise ValueError('Boundary mismatch')
    rng=random.Random(seed);settings={};log=[];times={}
    for g,name,d in ds:
        for m in (original,alt):
            switch(m);settings[name,m]=loops(convert,d,2200000)
        times[name]=[]
    for block in range(11):
        rng.shuffle(ds)
        for g,name,d in ds:
            seq=[original,alt];rng.shuffle(seq);dt={}
            for mod in seq:
                switch(mod);dt[mod]=wall(convert,d,settings[name,mod])
            n,k=settings[name,original],settings[name,alt]
            times[name].append((dt[alt]/k)/(dt[original]/n))
            log.append(dict(group=g,release=name,block=block+1,patch_first=int(seq[0] is alt),stock_ns=dt[original],stock_loops=n,patch_ns=dt[alt],patch_loops=k))
    writecsv(dest/'disk.csv',log);writecsv(dest/'outputs.csv',checks)
    summary={}
    for group in ('original','new','external'):
        vals=[st.median(times[name]) for g,name,d in ds if g==group]
        summary[group]=dict(n=len(vals),ratio=st.median(vals),win10=sum(v<=.9 for v in vals),regress5=sum(v>1.05 for v in vals))
    print(seed,summary,flush=True);save(dest/'disk.json',summary)


def main(args):
    if sys.version_info[:4]!=(3,15,3,'final'):raise RuntimeError('Use CPython 3.15.3')
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    folder=args.data.resolve();choice=args.selection.resolve()
    # test_zip can retain an open wheel via the interpreter's zip caches on
    # Windows. Let the worker exit before the parent disposes of the directory.
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as t:
        if args.suite:
            subprocess.run([sys.executable,'-I','-B','-c',
              'import sys;sys.path.insert(0,sys.argv[1]);from integration import run_suite;run_suite(*sys.argv[2:])',
              str(ROOT),str(folder),str(choice),str(out),args.suite],cwd=t,timeout=150,check=True)
        else:
            tmp=Path(t).resolve()
            try:
                alt,_=stage(folder,tmp,False,choice)
                timed(folder,tmp,alt,args.seed,out)
            finally:
                switch(original)


def run_suite(folder,choice,out,variant):
    tmp=Path.cwd();tempfile.tempdir=str(tmp)
    alt,lib=stage(Path(folder),tmp,True,Path(choice))
    stats=suite(lib,variant,original if variant=='stock' else alt)
    save(Path(out)/'unittest.json',stats)
    if not stats['ok']:raise SystemExit(1)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--selection',type=Path,default=ROOT/'evidence/cpython')
    p.add_argument('--suite',choices=['stock','patched']);p.add_argument('--seed',type=int,default=17001)
    main(p.parse_args())
