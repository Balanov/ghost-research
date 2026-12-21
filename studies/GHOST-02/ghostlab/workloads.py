"""Vetted operation bindings. Static discovery never uses the names below.

This file, not a downloaded manifest, is the trusted execution allowlist.
No arbitrary repository files, decorators, imports or setup scripts are run.
"""
import ast, email, json, random, re, unicodedata, sys
from importlib.metadata import _adapters
from pathlib import Path
from .sources import ROOT,load,sha


PINS=[
 ('cpython','Lib/importlib/metadata/_adapters.py','json','map','metadata','af98bc5cbaca4fac66ae9a11119859adf7333980e6ad565e2415b9bb41f32065'),
 ('django','django/utils/text.py','slugify','regex','slug','b5894a19094ce4a3b2044aac5b785ef72786081a0348f3d4fb690966608d11be'),
 ('pip','pip/_vendor/distlib/util.py','normalize_name','regex','package','bcc3c6bec4b88fd845e98f64dd3ca89b569a1cb6f4ac5999004cb378075e97dc'),
 ('setuptools','setuptools/_normalization.py','safe_identifier','regex','identifier','b7e49e5dcd23536c1e418f41037a869514e1cc1343d6860ae47a73835ff9df78')]


def registry():
    return {(p,path,func,kind):dict(digest=h,workload=job) for p,path,func,kind,job,h in PINS}


def read_inputs(folder):
    data=[]
    lock=load(ROOT/'sources.lock.json')['panel']
    for tag,m in sorted(lock.items()):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+@[0-9A-Za-z.-]+',tag):raise ValueError('Bad key')
        buf=(Path(folder)/'inputs'/(tag+'.bin')).read_bytes()
        if sha(buf)!=m['metadata_sha256']:raise ValueError('Invalid metadata digest')
        data.append((m['group'],tag,buf))
    if [sum(g==k for g,_,_ in data) for k in ('original','new','external')]!=[20,20,12]:raise ValueError('Bad panels')
    return data


def parse(buf):return _adapters.Message(email.message_from_string(buf.decode('utf-8')))

def encode(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode('utf8')


def unit(src,name):
    tree=ast.parse(src)
    target,=[x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==name]
    target.decorator_list=[]  # plain str, not Django's lazy proxy; CPython property body only
    bindings=[x for x in tree.body if isinstance(x,ast.Assign) and len(x.targets)==1
              and isinstance(x.targets[0],ast.Name) and x.targets[0].id.startswith('_ghost_rx_')]
    subset=ast.Module(body=bindings+[target],type_ignores=[])
    namespace={'re':re,'unicodedata':unicodedata,'FoldedCase':_adapters.FoldedCase}
    exec(compile(subset,'<reviewed unit>','exec',dont_inherit=True),namespace)
    return namespace[name]


def bind(bundle,variant=None):
    site=bundle['site'];rec=bundle['record']
    check=(rec['project'],rec['path'],site.name,site.family)
    expected=registry()[check]
    if bundle['digest']!=expected['digest'] or bundle['workload']!=expected['workload'] or sha(bundle['src'].encode('utf8'))!=expected['digest']:
        raise ValueError('Refuse execution of unreviewed code')
    # Derive the executable candidates locally from the checked source. Do not
    # accept paths to arbitrary patches or dynamically imported plugins.
    from .miner import discover
    origin=bundle['src']
    if variant is not None:
        matched,=[s for s in discover(origin) if s.name==site.name and s.family==site.family]
        new=matched.variants[variant]
        if site.variants[variant]!=new:raise ValueError('Untrusted variant')
        origin=new
    operation=unit(origin,site.name)
    if bundle['workload']=='metadata':
        return lambda raw:encode(operation(parse(raw)))
    return lambda batch:tuple(operation(*args) for args in batch)


def fixture(workload,raw):
    if workload=='metadata':return raw
    headers=email.message_from_string(raw.decode('utf8'))
    if workload=='slug':
        text=[v for k,v in headers.items() if k.lower() in ('summary','name','classifier')]
        return [(v,u) for v in text for u in (False,True)]
    names=[]
    for k,v in headers.items():
        if k.lower() not in ('name','requires-dist','provides-extra'):continue
        m=re.match(r'\s*([a-zA-Z0-9][a-zA-Z0-9._-]*)',v)
        if m:names.append((m.group(1),))
    if not names:raise ValueError('No valid input names')
    return names


def boundaries(workload):
    rng=random.Random(60012)
    if workload=='metadata':
        yield b'Name: foo\nX-Z: a\nX_Z: b\nX-Z: c\n\nbody'
        yield b'Keywords: a b\nclassifier: x\nClassifier: y\nClassifier: x\n'
        yield b''
        fields=['Name','Keywords','KEYWORDS','Classifier','classifier','Requires-Dist','X-Z','X_Z','Version']
        for _ in range(300):
            yield (''.join(f'{rng.choice(fields)}: field {i}\n' for i in range(rng.randint(1,25)))+'\nTest text').encode()
    else:
        text=['','0','.a','é','a._-z','🚀','пример','A__--  b','!','a.b.c','X\tZ','___','Ångström','０abc']
        for _ in range(300):text.append(''.join(rng.choices('XY#- 09_é中a.+\t',k=rng.randrange(30))))
        for s in text:
            yield [(s,False),(s,True)] if workload=='slug' else [(s,)]
