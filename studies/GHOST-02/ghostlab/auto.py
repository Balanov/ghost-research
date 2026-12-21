"""Name-blind workload discovery. No exec, imports or callbacks from the target.

A verified expression is replayed by our own functions. This only certifies the
kernel on the named workloads; the surrounding module is deliberately not run.
"""
import ast, random, re, statistics as st
from pathlib import Path
from .miner import discover,patch,re_rebound
from .runner import wall,loops,tracepeak,difference,writecsv
from .learner import choose,decide
from .workloads import fixture,read_inputs
from .sources import source_units,local_units,ROOT,load,save,sha


def allowed(pattern,repl):
    if type(pattern)!=str or type(repl)!=str:return False
    if not (pattern.startswith('[') and pattern.endswith(']+') and 3<len(pattern)<=64):return False
    body=pattern[1:-2].removeprefix('^')
    if not body or not all(c.isascii() and (c.isalnum() or c in ' ._-') for c in body):return False
    if len(repl)>8 or not all(c in '-_. ' for c in repl):return False
    try:re.compile(pattern)
    except re.error:return False
    return True


def expression(fn):
    body=fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if fn.decorator_list or len(body)!=1 or not isinstance(body[0],ast.Return):return None
    a=fn.args
    if len(a.args)!=1 or a.posonlyargs or a.defaults or a.vararg or a.kwarg or a.kwonlyargs:return None
    if a.args[0].arg=='re':return None
    term=body[0].value;lower=False
    if isinstance(term,ast.Call) and isinstance(term.func,ast.Attribute) and term.func.attr=='lower' and not term.args and not term.keywords:
        lower=True;term=term.func.value
    if not isinstance(term,ast.Call) or term.keywords:return None
    if ast.unparse(term.func)!='re.sub' or len(term.args)!=3:return None
    p,r,x=term.args
    if not isinstance(p,ast.Constant) or not isinstance(r,ast.Constant) or not isinstance(x,ast.Name) or x.id!=a.args[0].arg:return None
    if not allowed(p.value,r.value):return None
    return p.value,r.value,lower


def verify_rewrite(src,site,plan,spec):
    # Read the emitted patch back as syntax. Its primitive must be exactly the
    # operation evaluated below, with the same constants and return form.
    t=ast.parse(src)
    fn,=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==site.name]
    assignment,=[n for n in t.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id.startswith('_ghost_rx_')]
    alias=assignment.targets[0].id;pattern,repl,lower=spec
    expected='re.compile('+repr(pattern)+')'+('.sub' if plan=='bound_all' else '')
    call=alias+('.sub' if plan=='pattern_all' else '')+'('+repr(repl)+','+fn.args.args[0].arg+')'+('.lower()' if lower else '')
    for a,b in [(assignment.value,expected),(fn.body[-1].value,call)]:
        if ast.dump(a)!=ast.dump(ast.parse(b,mode='eval').body):raise ValueError('Unsupported generated AST')


def replay(spec,plan):
    p,r,lower=spec
    rx=re.compile(p);bound=rx.sub
    if plan=='stock':
        if lower:return lambda xs:tuple(re.sub(p,r,x).lower() for x in xs)
        return lambda xs:tuple(re.sub(p,r,x) for x in xs)
    if plan=='bound_all':
        if lower:return lambda xs:tuple(bound(r,x).lower() for x in xs)
        return lambda xs:tuple(bound(r,x) for x in xs)
    if plan=='pattern_all':
        if lower:return lambda xs:tuple(rx.sub(r,x).lower() for x in xs)
        return lambda xs:tuple(rx.sub(r,x) for x in xs)
    raise ValueError(plan)


def recognize(src):
    tree=ast.parse(src)
    if re_rebound(tree) or any(isinstance(n,ast.alias) and n.name=='*' for n in ast.walk(tree)):return
    candidates={}
    for fn in tree.body:
        if isinstance(fn,ast.FunctionDef) and (spec:=expression(fn)) is not None:candidates[fn.lineno]=spec
    if not candidates:return
    for site in discover(src):
        if site.family!='regex' or site.line not in candidates:continue
        spec=candidates[site.line]
        funcs={'stock':replay(spec,'stock')}
        if set(site.variants)!={'bound_all','pattern_all'}:continue
        try:
            for plan,txt in site.variants.items():
                verify_rewrite(txt,site,plan,spec);funcs[plan]=replay(spec,plan)
        except (ValueError,SyntaxError):continue
        yield dict(site=site,funcs=funcs,spec=spec)


def run_trial(unit,data,out):
    out.mkdir();baseline=unit['funcs']['stock']
    train=[(tag,vals) for group,tag,vals in data if group=='original']
    holdout=[(tag,vals) for group,tag,vals in data if group=='external']
    controls=[['','___','abc','Django-42','a__b..z','Y+Z','café','я']]+[x for t,x in train]
    arms={p:fn for p,fn in unit['funcs'].items() if p!='stock' and difference(baseline,fn,controls) is None}
    rng=random.Random(912);rng.shuffle(train);pulls=[]
    def explore(plan,i):
        tag,vals=train[i%len(train)];f=arms[plan]
        n=loops(baseline,vals,700000);k=loops(f,vals,700000)
        if rng.randrange(2):u=wall(baseline,vals,n);v=wall(f,vals,k)
        else:v=wall(f,vals,k);u=wall(baseline,vals,n)
        pulls.append(dict(release=tag,stock_ns=u,stock_loops=n,patch_ns=v,patch_loops=k))
        return (v/k)/(u/n)
    winner,trace=choose(list(arms),explore,48)
    for r,b in zip(trace,pulls,strict=True):r.update(b)
    writecsv(out/'search.csv',trace)
    if winner is None:return dict(status='abstained')
    f=arms[winner]
    if difference(baseline,f,[x for t,x in holdout]) is not None:return dict(status='rejected_output')
    log=[];cases=[]
    for tag,vals in holdout:
        ratio=[];n=loops(baseline,vals,1600000);k=loops(f,vals,1600000)
        m0=tracepeak(baseline,vals);m1=tracepeak(f,vals)
        for i in range(11):
            first=rng.randrange(2)
            if first:u=wall(baseline,vals,n);v=wall(f,vals,k)
            else:v=wall(f,vals,k);u=wall(baseline,vals,n)
            ratio.append((v/k)/(u/n))
            log.append(dict(release=tag,round=i+1,stock_first=first,stock_ns=u,patch_ns=v,stock_loops=n,patch_loops=k,stock_peak=m0,patch_peak=m1))
        cases.append((st.median(ratio),m1/m0))
    writecsv(out/'pairs.csv',log)
    problems=decide(cases)
    return dict(winner=winner,scope='expression_replay_only',status='rejected' if problems else 'kernel_only',reasons=problems,
                cases=len(cases),ratio=st.median(v for v,_ in cases),peak_ratio=st.median(m for _,m in cases))


def explore(folder,out,local=None,limit=20):
    data=[(g,t,[x[0] for x in fixture('package',buf)]) for g,t,buf in read_inputs(folder)]
    if local is not None and out.resolve().is_relative_to(Path(local).resolve()):raise ValueError('Use an output folder outside the target')
    projects=[('local',local_units(local))] if local else [(n,source_units(folder,n,e)) for n,e in load(ROOT/'sources.lock.json')['sources'].items()]
    out.mkdir(parents=True,exist_ok=False);records=[];seen={};skipped=0;examined=0
    for project,units in projects:
        for rel,raw in units:
            if b're.sub' not in raw:continue
            examined+=1
            try:
                src=raw.decode('utf-8').replace('\r\n','\n');jobs=list(recognize(src))
            except (SyntaxError,ValueError,RecursionError,UnicodeError):skipped+=1;continue
            for job in jobs:
                if any(c in rel for c in ('\n','\r','\t')):continue
                key=job['spec'];site=job['site'];ident=f'case-{len(records)+1:03d}'
                if key not in seen:
                    if len(seen)>=limit:result={'status':'budget_exhausted'}
                    else:
                        result=run_trial(job,data,out/ident);seen[key]=(ident,result)
                else:
                    prior,result=seen[key];result={**result,'same_kernel_as':prior}
                if result['status']=='kernel_only':
                    (out/(ident+'.kernel-only.diff')).write_text(patch(rel,src,site.variants[result['winner']]),encoding='utf8',newline='\n')
                records.append(dict(project=project,path=rel,line=site.line,function=site.name,id=ident,**result))
    report=dict(candidates=records,examined=examined,skipped=skipped,distinct_measured=len(seen),scope='One process. Normalized expression replay only. Never a project validation.')
    save(out/'report.json',report);print('Auto-matched sites:',len(records),'distinct kernels:',len(seen))
