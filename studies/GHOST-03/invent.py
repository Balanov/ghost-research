"""GHOST-03: synthesize falsifiable membership experiments from source as inert data."""
from pathlib import Path
import ast,collections,csv,difflib,json,random,re,statistics as st,sys,time,warnings
from email.parser import BytesHeaderParser
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from corpus import sha,save,load,panel,sources
from learner import choose


def split_names(names):
    names=sorted(names,key=lambda s:sha(('gh03/'+s).encode()))
    cut=len(names)*2//5
    return names[:cut],names[cut:]


def shadowed(t):
    for n in ast.walk(t):
        if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Del)) and n.id in ('str','type'):return True
        if isinstance(n,ast.arg) and n.arg in ('str','type'):return True
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name in ('str','type'):return True
        if isinstance(n,ast.alias) and (n.asname or n.name.split('.')[0]) in ('type','str','*'):return True
    return False


def find(src,tree=None):
    tree=tree or ast.parse(src)
    if shadowed(tree):return []
    parents={c:p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    result=[]
    for node in ast.walk(tree):
        if not (isinstance(node,ast.Compare) and len(node.ops)==1 and isinstance(node.ops[0],(ast.In,ast.NotIn)) and isinstance(node.left,ast.Name)):continue
        rhs=node.comparators[0]
        if not isinstance(rhs,(ast.Tuple,ast.List)) or not 4<=len(rhs.elts)<=64:continue
        if not all(isinstance(x,ast.Constant) and type(x.value)==str and 0<len(x.value)<=96 for x in rhs.elts):continue
        labels=[x.value for x in rhs.elts]
        if len(set(labels))<4 or any(not s.isprintable() for s in labels):continue
        scope=node
        while scope in parents and not isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):scope=parents[scope]
        if not isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        params=[q.arg for q in (*scope.args.posonlyargs,*scope.args.args)]
        if params and params[0] in ('cls','self'):params=params[1:]
        pos=params.index(node.left.id) if node.left.id in params else -1
        body=scope.body[1:] if ast.get_docstring(scope) is not None else scope.body
        whole=len(body)==1 and isinstance(body[0],ast.Return) and body[0].value is node and pos>=0 and not scope.decorator_list
        result.append(dict(owner=scope.name,arg=pos,whole_return=whole,line=node.lineno,col=node.col_offset,
            last=node.end_lineno,end=node.end_col_offset,labels=labels,neg=isinstance(node.ops[0],ast.NotIn),
            kind='list' if isinstance(rhs,ast.List) else 'tuple',value=node.left.id))
    return result


def literals(text,tree=None):
    tree=tree or ast.parse(text);calls={};strings=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Constant) and type(n.value)==str and len(n.value)<=96 and n.value.isprintable():strings.append(n.value)
        if not isinstance(n,ast.Call):continue
        name=n.func.id if isinstance(n.func,ast.Name) else n.func.attr if isinstance(n.func,ast.Attribute) else None
        if not name:continue
        for i,a in enumerate(n.args):
            if isinstance(a,ast.Constant) and type(a.value)==str and len(a.value)<=96:
                calls.setdefault(name,{}).setdefault(i,[]).append(a.value)
    return calls,strings


def formula(site,plan,x):
    y=tuple(site['labels']);assert all(type(k)==str for k in y)
    rhs=repr(list(y) if site['kind']=='list' else y)
    op=' not in ' if site['neg'] else ' in '
    stock='('+x+op+rhs+')'
    if plan=='stock':return stock
    hit='('+x+' in {'+', '.join(map(repr,y))+'})'
    if plan=='front':hit='('+x+' == '+repr(y[0])+' or '+hit+')'
    fast='(not '+hit+')' if site['neg'] else hit
    if plan=='naive':return fast
    if plan not in ('front','guard'):raise ValueError(plan)
    return '('+fast+' if type('+x+') is str else '+stock+')'


def build(site):
    # Only a fixed identifier and repr of exact str constants enter execution.
    # No project expression, identifier, import, assertion or callback is run.
    result={}
    if not 4<=len(site['labels'])<=64 or any(type(v)!=str or len(v)>96 for v in site['labels']):raise ValueError('invalid literal')
    for arm in ('stock','naive','front','guard'):
        source='lambda v: '+formula(site,arm,'v')
        result[arm]=eval(compile(source,'<sealed membership>','eval'),{'__builtins__':{'str':str,'type':type}})
    return result


def rewrite(src,site,plan):
    lines=src.splitlines(keepends=True);i=site['line']-1;j=site['last']-1
    a=lines[i].encode()[:site['col']].decode();b=lines[j].encode()[site['end']:].decode()
    if '#' in ''.join(lines[i:j+1]):raise ValueError('would discard a comment')
    modified=''.join(lines[:i])+a+formula(site,plan,site['value'])+b+''.join(lines[j+1:]);ast.parse(modified)
    return modified


def eligible(runs):
    return len(runs)==3 and all(x['real']<=.90 and x['hits']<=1.05 and x['misses']<=1.05 for x in runs)


def cases(site):
    labels=site['labels'];miss='__ghost_miss__'
    while miss in labels:miss+='x'
    return labels+[k.upper() for k in labels]+[k+' ' for k in labels]+[miss,'','ø','é',None,0,True,[],{},set(),b'v']


def outcome(func,val):
    try:return ('value',func(val))
    except Exception as ex:return ('error',type(ex).__name__)


def challenge(site,direct,aux):
    inputs=cases(site)+direct+aux
    funcs=build(site);rejected={}
    for arm in ('naive','front','guard'):
        for val in inputs:
            a=outcome(funcs['stock'],val);b=outcome(funcs[arm],val)
            if a!=b:
                rejected[arm]=dict(input_type=type(val).__name__,reference=a,proposed=b);break
    return len(inputs),rejected


def names_by_project(path):
    result={}
    for n,buf in panel(path):
        msg=BytesHeaderParser().parsebytes(buf)
        names=[]
        for key,value in msg.items():
            if key.lower() in ('name','requires-dist','provides-extra'):
                m=re.match(r'\s*([A-Za-z0-9][a-zA-Z0-9._-]{0,95})',str(value))
                if m:names.append(m.group(1))
        result[n]=names
    return result


def workloads(cache):
    groups=names_by_project(cache);dev,test=split_names(groups)
    train=sorted({v for n in dev for v in groups[n]})
    hold=sorted({v for n in test for v in groups[n]}.difference(train))
    if not train or not hold:raise ValueError('No disjoint names')
    return train,hold


def a_project(folder,name):
    calls=collections.defaultdict(list);examples=set();found=[]
    stats=dict(project=name,library_files=0,test_files=0,parse_errors=0,matched=0,with_literal_hints=0,whole_returns=0)
    for path,raw in sources(folder,name):
        if any(t in path.lower().split('/') for t in ['vendor','vendored','_vendor','_vendored','build','dist']):continue
        try:
            src=raw.decode('utf-8-sig').replace('\r\n','\n');tree=ast.parse(src)
        except (SyntaxError,UnicodeError,RecursionError,ValueError):stats['parse_errors']+=1;continue
        file=path.lower();leaf=file.split('/')[-1]
        if any(p in ('test','tests','testing','examples','example','benchmarks') for p in file.split('/')) or leaf.startswith('test_') or leaf.endswith('_test.py'):
            stats['test_files']+=1;hints,strings=literals(src,tree)
            for f,positions in hints.items():
                for i,vals in positions.items():calls[f,i].extend(vals[:128])
            examples.update(strings[:512]);continue
        stats['library_files']+=1
        for s in find(src,tree):
            if '#' in ''.join(src.splitlines(True)[s['line']-1:s['last']]):continue
            found.append((path,src,s))
    output=[]
    for path,src,s in found:
        direct=sorted(set(calls[s['owner'],s['arg']]))[:128] if s['arg']>=0 else []
        aux=sorted(examples.intersection(s['labels']))+sorted(examples-set(s['labels']))[:32]
        tests,rejected=challenge(s,direct,aux)
        key=sha(json.dumps([s['kind'],s['neg'],s['labels']]).encode())
        rec=dict(project=name,file=path,owner=s['owner'],line=s['line'],whole_return=s['whole_return'],fingerprint=key,
             distinct=len(set(s['labels'])),literal_hints=len(direct),auxiliary_hints=len(aux),checks=tests,rejected=rejected)
        stats['matched']+=1;stats['with_literal_hints']+=bool(direct);stats['whole_returns']+=s['whole_return']
        output.append((rec,src,s))
    return stats,output


def scan_panel(folder):
    stats=[];records=[];queues={};seen=set();ordered=[]
    for project in sorted(load(ROOT/'panel.lock.json')['releases']):
        log,sites=a_project(folder,project);stats.append(log)
        records.extend(r for r,_,_ in sites)
        queues[project]=sorted(sites,key=lambda e:(-bool(e[0]['literal_hints']),-e[0]['distinct'],e[0]['file'],e[0]['line']))
    for depth in range(max(map(len,queues.values()),default=0)):
        for name,arr in queues.items():
            if depth>=len(arr):continue
            rec,src,site=arr[depth];finger=rec['fingerprint']
            if finger in seen:continue
            seen.add(finger)
            if len(ordered)<48:ordered.append((rec,src,site))
    return stats,records,ordered,len(seen)
