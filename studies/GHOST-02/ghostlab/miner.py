"""Syntactic hypotheses, not proof. No import, exec, subprocess, or model calls."""
import ast, difflib, io, tokenize
from dataclasses import dataclass
from .sources import sha,save

@dataclass
class Site:
    name:str
    line:int
    family:str
    reason:str
    variants:dict


def patch(path,old,new):
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                                         fromfile='a/'+path,tofile='b/'+path,n=3))


def bounds(line,node):
    # AST columns are UTF-8 offsets, not Unicode code point offsets.
    encoded=line.encode('utf8')
    return tuple(len(encoded[:c].decode('utf8')) for c in (node.col_offset,node.end_col_offset))


def rewrite(src,edits):
    lines=src.splitlines(keepends=True)
    for i,l,r,text in sorted(edits, reverse=True):
        lines[i-1]=lines[i-1][:l]+text+lines[i-1][r:]
    out=''.join(lines)
    ast.parse(out)
    return out


def label(n):return n.id if isinstance(n,ast.Name) else None

def own_nodes(fn):
    pending=list(fn.body)
    while pending:
        node=pending.pop()
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):continue
        yield node
        pending.extend(ast.iter_child_nodes(node))


def names_written(n):
    return {x.id for x in ast.walk(n) if isinstance(x,ast.Name) and isinstance(x.ctx,(ast.Store,ast.Del))}


def maps(src,lines,fn,nodes):
    helpers={n.name:n for n in fn.body if isinstance(n,ast.FunctionDef)}
    for ret in fn.body:
        if not isinstance(ret,ast.Return) or not isinstance(ret.value,ast.Call):continue
        sink=ret.value
        if label(sink.func) not in ('dict','list','tuple') or len(sink.args)!=1 or sink.keywords:continue
        outer=sink.args[0]
        if not (isinstance(outer,ast.Call) and label(outer.func)=='map' and len(outer.args)==2 and not outer.keywords):continue
        name=label(outer.args[0]);helper=helpers.get(name); inner=outer.args[1]
        if helper is None or helper.decorator_list or len(helper.args.args)!=1 or helper.args.defaults:continue
        if helper.args.posonlyargs or helper.args.kwonlyargs or helper.args.vararg or helper.args.kwarg:continue
        if any(isinstance(n,(ast.Yield,ast.YieldFrom,ast.Nonlocal,ast.Global,ast.Await)) for n in ast.walk(helper)):continue
        if not (isinstance(inner,ast.Call) and label(inner.func)=='map' and len(inner.args)==2 and not inner.keywords):continue
        converter=label(inner.args[0]); seq=label(inner.args[1])
        if not converter or not seq or inner.lineno!=inner.end_lineno:continue
        if any(k in src for k in ('_ghost_cache','_ghost_item')):continue
        arg=helper.args.args[0]; orig=arg.arg
        line=lines[helper.lineno-1];indent=line[:len(line)-len(line.lstrip())]
        if arg.annotation or helper.lineno!=arg.lineno or helper.body[0].lineno<=helper.lineno:continue
        if not line.rstrip().endswith(':') or ast.get_docstring(helper):continue
        bl=lines[helper.body[0].lineno-1];sub=bl[:len(bl)-len(bl.lstrip())]
        sch=(helper.lineno,0,0,indent+'from functools import cache as _ghost_cache\n'+indent+'@_ghost_cache\n')
        a,b=bounds(line,arg);i,j=bounds(lines[inner.lineno-1],inner)
        decorate=[sch,(helper.lineno,a,b,'_ghost_item'),(helper.body[0].lineno,0,0,sub+orig+' = '+converter+'(_ghost_item)\n'),(inner.lineno,i,j,seq)]
        variants={'cache_raw':rewrite(src,decorate),'cache_normalized':rewrite(src,[sch])}
        if label(sink.func)=='dict':
            q=inner.args[1];u,v=bounds(lines[q.lineno-1],q)
            variants['unique_first']=rewrite(src,[(q.lineno,u,v,'dict.fromkeys('+seq+')')])
        yield Site(fn.name,fn.lineno,'map','Nested materialized map: repeated keys can recompute a local transform. Check purity, hashability, collisions and identity.',variants)


RX={'sub':3,'subn':3,'match':2,'search':2,'fullmatch':2,'findall':2,'split':2,'finditer':2}

def regex(src,lines,fn,nodes):
    if '_ghost_rx_' in src or 're' in names_written(fn) or any(isinstance(n,ast.arg) and n.arg=='re' for n in ast.walk(fn)):return
    eligible=[]
    for n in nodes:
        if not isinstance(n,ast.Call) or not isinstance(n.func,ast.Attribute) or label(n.func.value)!='re':continue
        op=n.func.attr
        if len(n.args)!=RX.get(op) or n.keywords or n.lineno!=n.end_lineno:continue
        if not isinstance(n.args[0],ast.Constant) or not isinstance(n.args[0].value,(str,bytes)):continue
        if any(isinstance(q,ast.Starred) for q in n.args):continue
        eligible.append(n)
    if not eligible:return
    eligible.sort(key=lambda n:(n.lineno,n.col_offset))
    # Avoid overlapping replacements and nested calls inside a changed prefix.
    for x,y in zip(eligible,eligible[1:]):
        if x.end_lineno==y.lineno and x.end_col_offset>y.col_offset:return
    if len(eligible)>10:return
    start=min([q.lineno for q in fn.decorator_list]+[fn.lineno]);variants={}
    for mode in ('pattern','bound'):
        for take in ([eligible]+([[e] for e in eligible] if 1<len(eligible)<=4 else [])):
            header=[]; sub=[]
            for n in take:
                line=lines[n.lineno-1];a,_=bounds(line,n);b,_=bounds(line,n.args[1])
                alias='_ghost_rx_'+str(n.lineno)+'_'+str(n.col_offset)
                op='.'+n.func.attr
                header.append(alias+' = re.compile('+repr(n.args[0].value)+')'+(op if mode=='bound' else '')+'\n')
                sub.append((n.lineno,a,b,alias+(op if mode=='pattern' else '')+'('))
            key=mode+('_all' if take is eligible else '_'+str(take[0].lineno)+'_'+str(take[0].col_offset))
            variants[key]=rewrite(src,sub+[(start,0,0,''.join(header)+'\n')])
    yield Site(fn.name,fn.lineno,'regex','Reuse a bound method or compiled pattern. The re module already caches patterns; check hot dispatch, cold import cost and invalid inputs.',variants)


def loop(src,lines,fn,nodes):
    param={arg.arg for arg in fn.args.args}
    for n in nodes:
        if not isinstance(n,ast.For):continue
        stable=param-names_written(n)
        calls=[c for st in n.body for c in ast.walk(st) if isinstance(c,ast.Call) and not c.args and not c.keywords
               and isinstance(c.func,ast.Attribute) and c.func.attr in ('lower','upper','casefold','strip','rstrip','lstrip')
               and label(c.func.value) in stable and c.lineno==c.end_lineno and c.lineno>n.lineno]
        if not calls:continue
        c=calls[0];alias='_ghost_invariant_'+str(n.lineno)
        if alias in src:continue
        line=lines[n.lineno-1];indent=line[:len(line)-len(line.lstrip())];q=lines[c.lineno-1];a,b=bounds(q,c)
        new=rewrite(src,[(n.lineno,0,0,indent+alias+' = '+q[a:b]+'\n'),(c.lineno,a,b,alias)])
        yield Site(fn.name,fn.lineno,'loop','Candidate invariant. Check empty iterables, exceptions, type, mutation and side effects before hoisting.',{'invariant_'+str(n.lineno):new})


def re_rebound(tree):
    # Avoid suggesting compiled regex primitives after an import rebinds re.
    for stmt in ast.walk(tree):
        if isinstance(stmt,(ast.ImportFrom,ast.Import)):
            for alias in stmt.names:
                bound=alias.asname or alias.name.split('.')[0]
                if bound=='re' and not (isinstance(stmt,ast.Import) and alias.name=='re' and alias.asname is None):return True
        elif isinstance(stmt,(ast.FunctionDef,ast.ClassDef)) and stmt.name=='re':return True
        elif isinstance(stmt,ast.Name) and stmt.id=='re' and isinstance(stmt.ctx,(ast.Store,ast.Del)):return True
    return False


def discover(src):
    tree=ast.parse(src);lines=src.splitlines(True);matches=[]
    imports=[n.lineno for n in tree.body if isinstance(n,ast.Import) and any(x.name=='re' and not x.asname for x in n.names)]
    if imports and re_rebound(tree):imports=[]
    for fn in ast.walk(tree):
        if not isinstance(fn,ast.FunctionDef):continue
        nodes=list(own_nodes(fn))
        try:
            matches.extend(maps(src,lines,fn,nodes))
            if fn.col_offset==0 and imports and min(imports)<fn.lineno:matches.extend(regex(src,lines,fn,nodes))
            matches.extend(loop(src,lines,fn,nodes))
        except (SyntaxError,UnicodeError,IndexError,ValueError):continue
    return matches


def scan(project, units, out, trusted, limit=10):
    """Only reviewed SHA-pinned inputs are retained in memory for dynamic validation."""
    out.mkdir(parents=True,exist_ok=False)
    stats=dict(project=project,files=0,parsed=0,parse_errors=0,sites=0,variants=0,previews=0)
    records=[];failures=[]
    for path,raw in units:
        stats['files']+=1
        try:
            encoding=tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
            if encoding.lower() not in ('ascii','utf-8','utf-8-sig','iso-8859-1','latin-1'):raise ValueError('encoding')
            src=raw.decode(encoding).replace('\r\n','\n')
            sites=discover(src)
        except (SyntaxError,ValueError,UnicodeError,RecursionError,LookupError) as exc:
            stats['parse_errors']+=1;failures.append([path,type(exc).__name__]);continue
        stats['parsed']+=1
        for site in sites:
            ident=f'site-{len(records)+1:05d}'
            record=dict(project=project,id=ident,path=path,sha256=sha(raw),function=site.name,line=site.line,
                        family=site.family,reason=site.reason,variants=list(site.variants),status='needs_workload')
            records.append(record);stats['variants']+=len(site.variants)
            key=(project,path,site.name,site.family)
            if key in trusted:
                if trusted[key]['digest']!=record['sha256']:raise ValueError('Reviewed source digest changed')
                if 'site' in trusted[key]:raise ValueError('Ambiguous function')
                trusted[key].update(site=site,record=record,src=src);record['status']='workload_available'
            if stats['previews']<limit:
                method=next(iter(site.variants));filename=ident+'-'+method+'.unverified.diff'
                (out/filename).write_text(patch(path,src,site.variants[method]),encoding='utf8',newline='\n')
                record['unverified_preview']=filename;stats['previews']+=1
    stats['sites']=len(records)
    save(out/'sites.json',records);save(out/'summary.json',stats);save(out/'errors.json',failures)
    return stats,records
