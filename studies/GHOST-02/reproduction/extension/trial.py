"""GHOST follow-up. No network access or third-party code during measurement."""
from pathlib import Path
import argparse, csv, gc, hashlib, json, platform, random, statistics, sys, time, tracemalloc
from functools import partial
sys.path.insert(0,str(Path(__file__).resolve().parent))
from candidates import ROOT, ORIG, LOOKUP, CONVERT, parse, wire, convert, check, count_get_all
from ghost import cases
from swap import fixtures

SEED=740421
ROUNDS=15


def lookup_inputs():
    near,far,keys=fixtures()
    yield 'swap','near',near,keys
    yield 'swap','far',far,keys
    rng=random.Random(SEED+1)
    for distinct in (1,2,8,32,128):
        pool=list(range(1024))
        choices={'front':pool[:distinct],'back':pool[-distinct:],
                 'spread':rng.sample(pool,distinct),'absent':list(range(1024,1024+distinct))}
        for shape,values in choices.items():
            keys=[f'{v:04d}' for v in values for _ in range(128//distinct)]
            yield 'stress',f'{shape}-{distinct}-cluster',near,keys[:]
            rng.shuffle(keys)
            yield 'stress',f'{shape}-{distinct}-shuffle',near,keys
    hot=['0001']*112+[f'{j:04d}' for j in range(970,986)]
    half=[f'{i:04d}' for i in range(992,1056)]*2
    for tag,seq in [('skew',hot),('mixed',half)]:
        rng.shuffle(seq)
        yield 'stress',tag,near,seq
    panel=json.loads((ORIG/'data/manifests.json').read_text('utf8'))
    for (pkg,regime),(rows,keys) in cases(panel).items():
        if pkg!='control':
            yield 'paths',pkg+'-'+regime,rows,keys


def metadata_inputs(directory):
    if directory is not None:
        locked=json.loads((ROOT/'wheels.json').read_text('utf8'))
        for tag,info in locked.items():
            blob=(directory/(tag+'.bin')).read_bytes()
            if hashlib.sha256(blob).hexdigest()!=info['metadata_sha256']:
                raise ValueError(tag)
            yield info['group'],tag,blob
    for n in (1,8,32,128,512):
        text='Metadata-Version: 2.3\nName: test-case\nVersion: 1.0\n'
        text+=''.join(f'Requires-Dist: demo-{j}>=1.0\n' for j in range(n))
        yield 'synthetic',f'repeats-{n}',text.encode()


def build(directory):
    jobs={};details=[]
    for panel,name,rows,keys in lookup_inputs():
        jobs[panel,name,'lookup']={m:partial(fn,rows,keys) for m,fn in LOOKUP.items()}
        for fn in LOOKUP.values():check(rows,keys,fn(rows,keys))
        details.append([panel,name,len(rows),len(keys),len(set(keys)),'','',''])
    for panel,name,raw in metadata_inputs(directory):
        msg=parse(raw)
        expected=wire(msg.json)
        jobs[panel,name,'mapping']={m:partial(fn,msg) for m,fn in CONVERT.items()}
        jobs[panel,name,'pipeline']={m:partial(convert,raw,fn) for m,fn in CONVERT.items()}
        for fn in CONVERT.values():
            if wire(fn(msg))!=expected or convert(raw,fn)!=expected:
                raise ValueError('Output mismatch: '+name)
        details.append([panel,name,len(raw),len(list(msg)),len(set(msg)),
                        count_get_all(raw,CONVERT['stdlib']),count_get_all(raw,CONVERT['cached']),
                        hashlib.sha256(expected).hexdigest()])
    return jobs,details


def elapsed(fn,n):
    t0=time.perf_counter_ns()
    for _ in range(n):
        fn()
    return time.perf_counter_ns()-t0


def calibrate(fn):
    n=1
    while True:
        dt=elapsed(fn,n)
        if dt>=750000 or n>=30000:
            return min(30000,max(1,round(n*2000000/max(1,dt))))
        n*=4


def memory(fn):
    samples=[]
    for _ in range(3):
        gc.collect()
        tracemalloc.start()
        try:
            obj=fn()
            samples.append(tracemalloc.get_traced_memory()[1])
            del obj
        finally:
            tracemalloc.stop()
    return statistics.median(samples)


def main(out,cache):
    if sys.version_info[:4]!=(3,15,3,'final'):
        raise RuntimeError('Use CPython 3.15.3; the adapter under test is private and version-specific.')
    jobs,details=build(cache)
    out.mkdir(parents=True,exist_ok=False)
    inputs=['candidates.py','trial.py','PROTOCOL.md','wheels.json']
    meta=dict(python=platform.python_version(),system=platform.system(),arch=platform.machine(),seed=SEED,
              rounds=ROUNDS, sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in inputs})
    (out/'protocol.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    with (out/'inputs.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['panel','case','rows_or_bytes','requests_or_headers','distinct','get_all_stock','get_all_cached','output_sha256']);w.writerows(details)
    rng=random.Random(SEED);order=list(jobs);rng.shuffle(order)
    print('Validated',len(order),'tasks on',len(details),'inputs; timing...',flush=True)
    params={}
    for job in order:
        for variant,fn in jobs[job].items():
            params[job,variant]=calibrate(fn),memory(fn)
    with (out/'observations.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['panel','case','scope','round','position','variant','loops','elapsed_ns','peak_bytes'])
        for rnd in range(1,ROUNDS+1):
            rng.shuffle(order)
            for job in order:
                variants=list(jobs[job]);rng.shuffle(variants)
                for i,m in enumerate(variants):
                    n,peak=params[job,m]
                    d=elapsed(jobs[job][m],n)
                    w.writerow([*job,rnd,i+1,m,n,d,peak])
            f.flush()
    print('Done:',sum(len(j) for j in jobs.values())*ROUNDS,'measurements')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--cache',type=Path,help='Authenticated METADATA from fetch_inputs.py; otherwise run the offline subset')
    args=p.parse_args();main(args.out,args.cache)
