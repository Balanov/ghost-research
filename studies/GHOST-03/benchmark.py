"""End-to-end inventory and per-file timings, in three fresh processes."""
import csv, gc, hashlib, json, platform, random, statistics as st, subprocess, sys, tempfile, time, tracemalloc
from pathlib import Path
from importlib import metadata as md
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'cpython')]
from corpus import panel,sha,save,load
from matrix import stock,check
from challenger import base,patched


def switch(mod):
    sys.modules['importlib.metadata._adapters']=mod
    md._adapters=mod


def wire(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode('utf8')
def inventory(path):
    # No shortcut for any arm. Include discovery, sorting, file I/O, parsing and serialization.
    ds=sorted(md.distributions(path=[str(path)]),key=lambda d:d._path.name)
    return wire([d.metadata.json for d in ds])

def single(raw):return wire(md.Distribution._assemble_message(raw.decode('utf8')).json)

def timeblock(fn,x,n):
    start=time.perf_counter_ns()
    for _ in range(n):fn(x)
    return time.perf_counter_ns()-start

def savecsv(path,rows):
    with path.open('x',encoding='utf8',newline='') as out:
        w=csv.DictWriter(out,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def peak(fn,x):
    vals=[]
    for _ in range(3):
        gc.collect();tracemalloc.start()
        try:
            out=fn(x);vals.append(tracemalloc.get_traced_memory()[1]);del out
        finally:tracemalloc.stop()
    return st.median(vals)


def main(src,cache,dest,seed):
    dest.mkdir(parents=True,exist_ok=False)
    data=base(src);rng=random.Random(seed);docs=dict(panel(cache));actual=len(docs)
    check(actual==100,'Expected full input panel')
    with tempfile.TemporaryDirectory(dir=Path.cwd(),prefix='ab') as tmp:
        root=Path(tmp); d=root/'packages';d.mkdir()
        for name,buf in docs.items():
            p=d/(name.replace('-','_')+'-1.dist-info');p.mkdir();(p/'METADATA').write_bytes(buf)
        mods={'stock':stock,'cached':patched(data,root/'cache','cached'),'grouped':patched(data,root/'group','grouped')}
        scenarios={'ALL':(inventory,d),'one':(single,b'Name: demo\nVersion: 1\nRequires-Dist: one\n')}
        scenarios.update({k:(single,v) for k,v in docs.items()})
        # Fail before timing if even a single byte or record count changes.
        fingerprints=[];calibration={}
        for key,(fn,arg) in scenarios.items():
            switch(stock);ref=fn(arg)
            if key=='ALL':check(len(json.loads(ref))==actual,'Missing project')
            for variant,mod in mods.items():
                switch(mod)
                check(type(md.Distribution._assemble_message('Name: check\n')) is mod.Message,'Adapter not active')
                output=fn(arg);check(output==ref,'Output mismatch: '+key+' '+variant)
                fingerprints.append(dict(case=key,arm=variant,bytes=len(output),sha256=sha(output)))
                if key!='ALL':
                    n=max(1,min(500,round(3000000/max(1,timeblock(fn,arg,3)))))
                    calibration[key,variant]=n
        savecsv(dest/'outputs.csv',fingerprints)
        raw=[]
        def block(key,idx):
            arms=list(mods);rng.shuffle(arms);fn,x=scenarios[key]
            for pos,arm in enumerate(arms,1):
                switch(mods[arm]);n=calibration.get((key,arm),1);duration=timeblock(fn,x,n)
                raw.append(dict(case=key,block=idx,position=pos,arm=arm,loops=n,ns=duration))
        for rnd in range(1,16):block('ALL',rnd)
        mem={}
        for key,m in mods.items():
            switch(m);mem[key]=peak(inventory,d)
        sequence=[*docs,'one']
        for rnd in range(1,12):
            rng.shuffle(sequence)
            for name in sequence:block(name,rnd)
        savecsv(dest/'timings.csv',raw);switch(stock)
        save(dest/'runtime.json',dict(version=platform.python_version(),os=platform.system(),seed=seed,inventory_peak=mem,documents=actual))
    print(seed,len(raw),'timings;',len(fingerprints),'matching output records; peaks',mem,flush=True)

if __name__=='__main__':
    check(sys.version_info[:4]==(3,15,3,'final'),'Run with CPython 3.15.3')
    if len(sys.argv)==4:
        for index in (1,2,3):
            subprocess.run([sys.executable,'-I','-B',__file__,sys.argv[1],sys.argv[2],str(Path(sys.argv[3])/f'run{index}'),str(90300+index)],check=True,timeout=240)
    elif len(sys.argv)==5:main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),int(sys.argv[4]))
    else:raise SystemExit('benchmark.py PATH_TO_CPYTHON_TAR_XZ PANEL_CACHE OUTPUT_DIR')
