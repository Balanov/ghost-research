"""Post hoc: mine inert metadata snippets; measure input support, not project execution."""
from pathlib import Path
import argparse,ast,collections,csv,hashlib,json,re,sys,tempfile,textwrap,warnings
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'cpython')]
from corpus import sources,load,save,sha
from invent import workloads,literals
from challenger import base,patched
from matrix import stock,check
from benchmark import single,switch


def test_file(p):
    p=p.lower();name=p.split('/')[-1]
    return 'tests' in p.split('/') or 'test' in p.split('/') or name.startswith('test_') or name.endswith('_test.py')


def examples(source):
    tree=ast.parse(source)
    class Collect(ast.NodeVisitor):
        def __init__(self):self.samples=[]
        def visit_JoinedStr(self,node):pass
        def visit_Constant(self,node):
            v=node.value
            if type(v) is bytes:
                try:v=v.decode('utf8')
                except UnicodeError:return
            if type(v)!=str or not 20<=len(v)<=100000 or 'name:' not in v.lower():return
            block=textwrap.dedent(v).lstrip('\r\n')
            head=block.replace('\r\n','\n').split('\n\n',1)[0]
            names={x.lower() for x in re.findall(r'^([a-zA-Z][a-zA-Z0-9_-]+):',head,re.M)}
            if {'name','version'}<=names and 'metadata-version' in names and re.match('^[A-Za-z-]+:',head):
                self.samples.append((node.lineno,block.encode('utf8')))
    c=Collect();c.visit(tree);return c.samples,tree


def produce(src,cache,discovery,out,prior=None):
    out.mkdir(parents=True,exist_ok=False);seen=set();cases=[];hints=collections.defaultdict(set);errors=0
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',SyntaxWarning)
        for name in sorted(load(ROOT/'panel.lock.json')['releases']):
            for path,raw in sources(cache,name):
                if not test_file(path):continue
                try:
                    buf=raw.decode('utf-8-sig');found,tree=examples(buf)
                except (UnicodeError,SyntaxError,ValueError,RecursionError):errors+=1;continue
                for line,b in found:
                    if sha(b) in seen:continue
                    seen.add(sha(b));cases.append((name,path,line,b))
                _,strings=literals(buf,tree);hints[name].update(strings)
    mined=len(cases);nprojects=len({p for p,_,_,_ in cases})
    if prior:
        for key,item in load(ROOT/'prior.lock.json').items():
            if not re.fullmatch('[a-zA-Z0-9_.-]+@[0-9a-zA-Z.-]+',key):raise ValueError('Bad input key')
            buf=(prior/(key+'.bin')).read_bytes()
            check(sha(buf)==item['metadata_sha256'],'Old input changed')
            cases.append((key,'previous-panel',0,buf))
    rows=[];bad=[];nogold=[]
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
        data=base(src);mods={'stock':stock,'cached':patched(data,Path(d)/'b','cached'),'grouped':patched(data,Path(d)/'c','grouped')}
        try:
            for name,file,line,buf in cases:
                row=dict(project=name,member=file,line=line,input_sha=sha(buf));results=[]
                for variant,mod in mods.items():
                    switch(mod)
                    try:
                        v=single(buf);receipt=sha(v)
                    except (TypeError,ValueError,KeyError,UnicodeError) as e:receipt='error:'+type(e).__name__
                    row[variant]=receipt;results.append(receipt)
                if len(set(results))!=1:bad.append(sha(buf))
                if results[0].startswith('error:'):nogold.append(sha(buf))
                rows.append(row)
        finally:switch(stock)
    train,hold=workloads(cache);audited=[]
    for r in load(discovery/'frozen.json')['entries']:
        keys=set(r['site']['labels']);project=r['origin']['project'];local=hints[project]
        hits=len(keys.intersection(hold));misses=len(hold)-hits
        audited.append(dict(id=r['id'],project=project,heldout_hits=hits,heldout_misses=misses,
               unlinked_same_project_literals=len(local),possible_matches=len(keys&local),
               usable_direct_hints=r['origin']['literal_hints'],coverage='abstain' if not hits or not misses or not r['origin']['literal_hints'] else 'check_manually'))
    for name,table in [('fixtures',rows),('coverage',audited)]:
        if not table:continue
        with (out/(name+'.csv')).open('x',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,list(table[0]),lineterminator='\n');w.writeheader();w.writerows(table)
    summary=dict(mined_unique=mined,mined_projects=nprojects,test_parse_errors=errors,total=len(rows),mismatch=bad,no_gold=nogold,
        heldout_hits=sum(r['heldout_hits'] for r in audited),heldout_queries=len(hold)*len(audited),
        any_unlinked_hits=sum(r['possible_matches']>0 for r in audited),abstain=sum(r['coverage']=='abstain' for r in audited))
    save(out/'summary.json',summary);print(summary)
    if bad:raise SystemExit(1)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('cache',type=Path);p.add_argument('discovery',type=Path);p.add_argument('out',type=Path);p.add_argument('--prior',type=Path)
    a=p.parse_args();produce(a.source,a.cache,a.discovery,a.out,a.prior)
