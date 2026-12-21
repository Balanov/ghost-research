"""Autonomous source-to-experiment loop. Only synthetic primitive code is run."""
import argparse,collections,csv,difflib,json,random,statistics as st,subprocess,sys,time,warnings
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from invent import scan_panel,build,rewrite,workloads,eligible
from corpus import save,sha,load
from learner import choose


def writecsv(p,rows):
    if not rows:return
    with p.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def block(fn,xs,n):
    start=time.perf_counter_ns()
    for _ in range(n):tuple(fn(v) for v in xs)
    return time.perf_counter_ns()-start


def pair(f,g,values,rng,goal):
    # Equal loop counts for arms in a block. Calibration and input generation are excluded.
    probe=block(f,values,4);block(g,values,4)
    count=max(1,min(3000,round(4*goal/max(1,probe))))
    first=rng.randrange(2)
    if first:a=block(f,values,count);b=block(g,values,count)
    else:b=block(g,values,count);a=block(f,values,count)
    return dict(loops=count,stock_first=first,stock_ns=a,patch_ns=b)


def controls(spec):
    labels=spec['labels'];hits=list(dict.fromkeys(labels))
    miss=[s+'__missing_'+str(i) for i,s in enumerate(hits)]
    miss=[s if s not in hits else '_'*120 for s in miss]
    # Ensure separately materialized string objects where possible.
    hits=[x.encode('utf8').decode('utf8') for x in hits]
    return dict(hits=hits*max(1,120//len(hits)),misses=miss*max(1,120//len(hits)),first=[hits[0]]*120)


def choose_one(site,rejected,train,rng):
    funcs=build(site);actions=[k for k in funcs if k!='stock' and k not in rejected]
    if not actions:return None,[]
    c=controls(site);dev={'names':train,'hits':c['hits'],'misses':c['misses']};extra=[]
    def measure(k,idx):
        kind=('names','hits','misses')[idx%3]
        obs=pair(funcs['stock'],funcs[k],dev[kind],rng,350000)
        extra.append(dict(workload=kind,**obs))
        return obs['patch_ns']/obs['stock_ns']
    winner,trace=choose(actions,measure,32)
    for a,b in zip(trace,extra,strict=True):a.update(b)
    return winner,trace


def plan(folder,dest):
    dest.mkdir(parents=True,exist_ok=False);(dest/'diffs').mkdir()
    train,hold=workloads(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',SyntaxWarning)
        census,all_sites,queue,distinct=scan_panel(folder)
    writecsv(dest/'projects.csv',census);save(dest/'sites.json',all_sites)
    selected=[];log=[];rng=random.Random(57001)
    for i,(rec,source,site) in enumerate(queue):
        ident='x%03d'%(i+1)
        winner,trace=choose_one(site,rec['rejected'],train,rng)
        log.extend(dict(id=ident,**x) for x in trace)
        entry=dict(id=ident,site=site,origin=rec,arm=winner)
        if winner:
            new=rewrite(source,site,winner)
            # Validate syntax in its full module, without imports or execution.
            compile(new,'<static-candidate>','exec',dont_inherit=True)
            diff=''.join(difflib.unified_diff(source.splitlines(True),new.splitlines(True),fromfile='a/'+rec['file'],tofile='b/'+rec['file'],n=1))
            target=dest/'diffs'/(ident+'.hypothesis.diff')
            target.write_text(diff,encoding='utf8',newline='\n');entry['diff_sha256']=sha(target.read_bytes())
        selected.append(entry)
    writecsv(dest/'learning.csv',log)
    summary=dict(projects=len(census),files=sum(c['library_files'] for c in census),tests=sum(c['test_files'] for c in census),
        errors=sum(c['parse_errors'] for c in census),sites=len(all_sites),unique=distinct,projects_with_sites=sum(c['matched']>0 for c in census),
        test_hints=sum(c['with_literal_hints'] for c in census),whole=sum(c['whole_returns'] for c in census),
        hints_used=sum(c['literal_hints'] for c in all_sites),checks=sum(c['checks'] for c in all_sites),
        naive_rejections=sum('naive' in r['rejected'] for r in all_sites),
        trials=len(queue),selected=sum(bool(s['arm']) for s in selected),train_names=len(train),hold_names=len(hold),
        train_sha=sha(json.dumps(train).encode()),hold_sha=sha(json.dumps(hold).encode()))
    save(dest/'frozen.json',dict(metrics=summary,entries=selected));print(summary,flush=True)


def confirm(folder,dest,k):
    lock=load(dest/'frozen.json');train,hold=workloads(folder)
    if set(train)&set(hold) or sha(json.dumps(hold).encode())!=lock['metrics']['hold_sha']:raise ValueError('Input drift')
    rng=random.Random(6110+k);tasks=[];rows=[]
    for job in lock['entries']:
        if not job['arm']:continue
        f=build(job['site']);base=f['stock'];cand=f[job['arm']]
        for label,seq in dict(real=hold,**controls(job['site'])).items():
            if [base(x) for x in seq]!=[cand(x) for x in seq]:raise ValueError('Validation mismatch')
            tasks.append((job['id'],label,seq,base,cand))
    for rnd in range(1,12):
        rng.shuffle(tasks)
        for ident,label,seq,base,cand in tasks:
            rows.append(dict(id=ident,workload=label,block=rnd,**pair(base,cand,seq,rng,600000)))
    writecsv(dest/f'pairs{k}.csv',rows);print('process',k,'pairs',len(rows),flush=True)


def conclude(dest):
    lock=load(dest/'frozen.json');series=collections.defaultdict(list);data=[]
    for k in (1,2,3):
        if not lock['metrics']['selected']:break
        with (dest/f'pairs{k}.csv').open(encoding='utf8',newline='') as stream:
            for r in csv.DictReader(stream):series[r['id'],k,r['workload']].append(int(r['patch_ns'])/int(r['stock_ns']))
    for job in lock['entries']:
        meta=job['origin'];row=dict(id=job['id'],project=meta['project'],file=meta['file'],line=meta['line'],function=meta['owner'],
               width=meta['distinct'],hints=meta['literal_hints'],picked=job['arm'] or 'none',verdict='abstain')
        runs=[]
        for i in (1,2,3):
            measured={}
            for label in ('real','hits','misses','first'):
                samples=series[job['id'],i,label]
                if job['arm'] and len(samples)!=11:raise ValueError('Incomplete evidence')
                measured[label]=st.median(samples) if samples else None
                row[f'{label}_{i}']=measured[label]
            runs.append(measured)
        if job['arm']:
            if not eligible(runs):row['verdict']='reject'
            elif any(x['first']>1.05 for x in runs):row['verdict']='conditional'
            else:row['verdict']='kernel_only'
        data.append(row)
    summary=dict(lock['metrics'],verdicts=dict(collections.Counter(r['verdict'] for r in data)),
                 observations=sum(len(x) for x in series.values()))
    print(summary,flush=True);return data,summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('cache',type=Path);p.add_argument('out',type=Path);p.add_argument('--worker',type=int,choices=[1,2,3]);a=p.parse_args()
    if a.worker:confirm(a.cache,a.out,a.worker)
    else:
        plan(a.cache,a.out)
        for k in (1,2,3):subprocess.run([sys.executable,'-I','-B',__file__,str(a.cache),str(a.out),'--worker',str(k)],timeout=200,check=True)
        rows,summary=conclude(a.out);writecsv(a.out/'decisions.csv',rows);save(a.out/'report.json',summary)
