"""Measured search and confirmation. Candidate auto-application is deliberately absent."""
from pathlib import Path
import csv,difflib,gc,json,math,platform,random,shutil,statistics as st,subprocess,sys,tempfile,time,tracemalloc
from .sources import ROOT,sha,save,load,source_units
from .miner import patch,scan
from .learner import choose,decide
from .workloads import registry,read_inputs,fixture,bind,boundaries,encode,parse


def output(fn,x):
    try:
        value=fn(x)
        return ('ok',type(value).__name__,value)
    except Exception as e:
        return ('exception',type(e).__name__,str(e))


def difference(a,b,values):
    for i,x in enumerate(values):
        u=output(a,x); v=output(b,x)
        if u!=v:return {'sample':i,'reference':u[0:2],'candidate':v[0:2]}
    return None


def wall(fn,arg,n):
    start=time.perf_counter_ns()
    for _ in range(n):fn(arg)
    return time.perf_counter_ns()-start


def loops(fn,arg,goal):
    n=1
    while True:
        dt=wall(fn,arg,n)
        if dt>=goal//3 or n>=10000:return min(20000,max(1,round(goal*n/max(dt,1))))
        n*=4


def tracepeak(fn,arg):
    values=[]
    for i in range(3):
        gc.collect();tracemalloc.start()
        try:
            result=fn(arg);values.append(tracemalloc.get_traced_memory()[1]);del result
        finally:tracemalloc.stop()
    return st.median(values)


def writecsv(path,rows):
    if not rows:return
    with path.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def apply_check(bundle,variant,directory):
    """Confirm complete-module compilation and exact application without a working tree."""
    src=bundle['src'];rel=bundle['record']['path'];new=bundle['site'].variants[variant]
    compile(new,'<candidate>','exec',dont_inherit=True)
    change=patch(rel,src,new)
    if not change:raise ValueError('No diff')
    with tempfile.TemporaryDirectory(dir=directory) as td:
        target=Path(td)/rel;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(src.encode('utf8'))
        if shutil.which('git'):
            subprocess.run(['git','apply','--no-index','--whitespace=nowarn','-'],cwd=td,input=change.encode('utf8'),
                           timeout=15,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            if target.read_text('utf8')!=new:raise ValueError('Unexpected patch result')
            return 'git applied and compared'
        target.write_bytes(new.encode('utf8'))
        return 'generated text compiled; git application not tested'


def trials(bundle,inputs,directory):
    # The controller is only given the development group and the boundary corpus.
    name=bundle['workload']; f=bind(bundle)
    dev=[(tag,fixture(name,buf)) for group,tag,buf in inputs if group=='original']
    if len(dev)!=20:raise ValueError('Incomplete discovery split')
    if name=='metadata' and difference(f,lambda raw:encode(parse(raw).json),[x for _,x in dev]):
        raise RuntimeError('Reference differs from installed runtime')
    edge=list(boundaries(name));results={};accepted={}
    for variant in bundle['site'].variants:
        detail={};results[variant]=detail
        try:
            detail['diff_check']=apply_check(bundle,variant,directory)
            new=bind(bundle,variant)
            if (mismatch:=difference(f,new,edge)) is not None:
                detail.update(status='rejected_boundary',counterexample=mismatch);continue
            if (mismatch:=difference(f,new,(v for k,v in dev))) is not None:
                detail.update(status='rejected_development',counterexample=mismatch);continue
            detail.update(status='eligible',boundaries=len(edge),development=len(dev));accepted[variant]=new
        except (ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as exc:
            detail.update(status='rejected_build',reason=type(exc).__name__)
    rnd=random.Random(3219);rnd.shuffle(dev);params={};log=[]
    def measure(arm,i):
        tag,arg=dev[i%len(dev)];g=accepted[arm]
        # Calibrate blocks separately; each timing includes one complete operation.
        for key,fn in (('stock',f),(arm,g)):
            if (key,tag) not in params:params[key,tag]=loops(fn,arg,800000)
        a=params['stock',tag];b=params[arm,tag];order=rnd.randrange(2)
        if order==0:u=wall(f,arg,a);v=wall(g,arg,b)
        else:v=wall(g,arg,b);u=wall(f,arg,a)
        log.append(dict(release=tag,stock_loops=a,patch_loops=b,stock_ns=u,patch_ns=v,patch_first=order))
        return (v/b)/(u/a)
    winner,trace=choose(list(accepted),measure,max(60,20*len(accepted)))
    for row,obs in zip(trace,log,strict=True):row.update(obs)
    writecsv(directory/'search.csv',trace)
    for m in accepted:
        samples=[r['ratio'] for r in trace if r['action']==m]
        results[m].update(pulls=len(samples),median_ratio=st.median(samples),
                          learned_reward=st.fmean(1/(1+r) for r in samples),status='selected' if m==winner else 'not_selected')
    origin=bundle['record']
    return dict(site=origin,workload=name,alternatives=results,winner=winner,status='needs_confirmation' if winner else 'abstained')


def confirm(bundle,inputs,choice,seed,out):
    out.mkdir(parents=True,exist_ok=False)
    a,b=bind(bundle),bind(bundle,choice)
    jobs=[];fingerprints=[]
    for group,tag,raw in inputs:
        if group=='original':continue
        x=fixture(bundle['workload'],raw)
        ref=a(x);candidate=b(x)
        if bundle['workload']=='metadata' and ref!=encode(parse(raw).json):raise ValueError('Stock reference mismatch')
        if ref!=candidate or type(ref)!=type(candidate):
            save(out/'verdict.json',dict(rejected=['incorrect'],release=tag));return
        digest=sha(ref if isinstance(ref,bytes) else encode(ref))
        fingerprints.append(dict(group=group,release=tag,sha256=digest,items=len(x) if not isinstance(x,bytes) else 1))
        jobs.append((group,tag,x))
    writecsv(out/'outputs.csv',fingerprints)
    rng=random.Random(seed);rng.shuffle(jobs);settings={}
    for _,tag,x in jobs:
        settings[tag]=[(loops(fn,x,2000000),tracepeak(fn,x)) for fn in (a,b)]
    pairs=[];per={tag:[] for _,tag,_ in jobs}
    for block in range(11):
        rng.shuffle(jobs)
        for group,tag,x in jobs:
            (n,m0),(k,m1)=settings[tag];first=rng.randrange(2)
            if first:dt1=wall(b,x,k);dt0=wall(a,x,n)
            else:dt0=wall(a,x,n);dt1=wall(b,x,k)
            per[tag].append((dt1/k)/(dt0/n))
            pairs.append(dict(group=group,release=tag,block=block+1,patch_first=first,stock_ns=dt0,stock_loops=n,
                              patch_ns=dt1,patch_loops=k,stock_peak=m0,patch_peak=m1))
    writecsv(out/'pairs.csv',pairs)
    verdict=dict(seed=seed,python=platform.python_version(),rejected=[])
    for group,count in [('new',20),('external',12)]:
        obs=[(st.median(per[tag]),settings[tag][1][1]/settings[tag][0][1]) for g,tag,_ in jobs if g==group]
        if len(obs)!=count:raise ValueError('Missing panel')
        failed=decide(obs)
        verdict['rejected']+=[group+':'+fail for fail in failed]
        verdict[group]=dict(n=len(obs),ratio=st.median(t for t,m in obs),peak_ratio=st.median(m for t,m in obs),
                           slower5=sum(t>1.05 for t,m in obs),win10=sum(t<=.9 for t,m in obs))
    save(out/'verdict.json',verdict)


def inventory(folder,out):
    reg=registry();stats=[]
    for name,entry in load(ROOT/'sources.lock.json')['sources'].items():
        counts,records=scan(name,source_units(folder,name,entry),out/'scan'/name,reg,limit=0)
        print(name,counts,flush=True);stats.append(counts)
    return reg,stats


def worker(folder,project,choice,seed,out):
    reg=registry();key,=[k for k in reg if k[0]==project]
    entry=load(ROOT/'sources.lock.json')['sources'][project]
    # Resolve only the pinned file; no candidate Python object crosses processes.
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        src=((path,data) for path,data in source_units(folder,project,entry) if path==key[1])
        scan(project,src,Path(d)/'audit',reg,limit=0)
    confirm(reg[key],read_inputs(folder),choice,seed,out)


def research(folder,out):
    if sys.version_info[:4]!=(3,15,3,'final'):raise RuntimeError('Use the locked CPython 3.15.3 runtime')
    out.mkdir(parents=True,exist_ok=False)
    inputs=read_inputs(folder);reg,stats=inventory(folder,out)
    tasks=[]
    for key,bundle in reg.items():
        name,path,func,family=key
        if 'site' not in bundle:
            tasks.append(dict(project=name,function=func,status='not_detected'));continue
        directory=out/name;directory.mkdir()
        state=trials(bundle,inputs,directory);state.update(project=name,function=func)
        save(directory/'selection.json',state);tasks.append(state)
        print('Selected',name,state['winner'],flush=True)
    # Freeze the full selection before the very first holdout timing.
    save(out/'frozen.json',tasks)
    for state in tasks:
        if state['status']!='needs_confirmation':continue
        name=state['project'];directory=out/name;choice=state['winner']
        bundle,=[b for k,b in reg.items() if k[0]==name]
        state['runs']=[];state['reason']=[]
        for n in range(1,4):
            path=directory/f'run{n}'
            subprocess.run([sys.executable,'-I','-B',str(ROOT/'ghost.py'),'_confirm',str(folder),name,choice,str(25030+n),str(path)],
                           check=True,timeout=180)
            result=load(path/'verdict.json');state['runs'].append(result);state['reason'].extend(result['rejected'])
            if 'incorrect' in result['rejected']:break
        state['status']='rejected' if state['reason'] else 'review_candidate'
        rel=bundle['record']['path']
        directory.joinpath(state['status']+'.diff').write_text(patch(rel,bundle['src'],bundle['site'].variants[choice]),encoding='utf8',newline='\n')
        print(name,state['status'],state['reason'],flush=True)
        save(directory/'verdict.json',state)
    save(out/'report.json',dict(runtime=platform.python_version(),system=platform.system(),policy='bounded UCB',scans=stats,tasks=tasks))
