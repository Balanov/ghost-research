"""Fetch pinned PyPI files as inert data. Nothing gets installed or imported."""
from pathlib import Path
import argparse, concurrent.futures as cf, hashlib, io, json, re, tarfile, urllib.parse, urllib.request, zipfile
ROOT=Path(__file__).resolve().parent
MIB=1024**2

def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
def load(p):return p.read_text(encoding='utf8') if p.suffix=='.txt' else json.loads(p.read_text('utf8'))

def fetch(url,limit):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.hostname not in {'pypi.org','files.pythonhosted.org'}:raise ValueError('Distribution hosts only')
    req=urllib.request.Request(url,headers={'User-Agent':'GHOST-Python-reproducibility-study/0.3'})
    with urllib.request.urlopen(req,timeout=35) as f:b=f.read(limit+1)
    if len(b)>limit:raise ValueError('Response size cap')
    return b

def discover(project):
    obj=json.loads(fetch('https://pypi.org/pypi/'+project+'/json',28*MIB))
    versions=[v for v in obj['releases'] if re.fullmatch(r'\d+(?:\.\d+){1,4}',v)]
    for ver in sorted(versions,key=lambda v:tuple(map(int,v.split('.'))),reverse=True):
        pool=[x for x in obj['releases'][ver] if not x.get('yanked') and x['upload_time_iso_8601'][:10]<='2026-06-01' and x['size']<=5*MIB]
        def first(s):
            a=sorted((f for f in pool if f['filename'].endswith(s)),key=lambda f:f['filename'])
            if a:return dict(url=a[0]['url'],sha256=a[0]['digests']['sha256'],size=a[0]['size'])
        wheel=first('none-any.whl');src=first('.tar.gz')
        if wheel and src:return dict(version=ver,wheel=wheel,source=src)
    raise ValueError('No eligible release')

def download(name,rec,cache):
    if not re.fullmatch('[a-z0-9.-]+',name):raise ValueError('Invalid project name')
    for kind in ('wheel','source'):
        item=rec[kind];p=cache/(name+'.'+kind)
        if p.is_file():raw=p.read_bytes()
        else:raw=fetch(item['url'],5*MIB)
        if len(raw)!=item['size'] or sha(raw)!=item['sha256']:raise ValueError('Unexpected digest '+kind)
        if not p.exists():p.write_bytes(raw)
    with zipfile.ZipFile(cache/(name+'.wheel')) as z:
        item,=[i for i in z.infolist() if i.filename.count('/')==1 and i.filename.endswith('.dist-info/METADATA')]
        if item.file_size>2*MIB:raise ValueError('METADATA size cap')
        b=z.read(item);b.decode('utf8')
        if 'metadata' in rec and rec['metadata']!=sha(b):raise ValueError('Wrong metadata')
        rec['metadata']=sha(b);rec['bytes']=len(b)
        (cache/(name+'.bin')).write_bytes(b)
    return rec

def prepare(cache):
    cache.mkdir(parents=True,exist_ok=True);lock=ROOT/'panel.lock.json';locked=lock.exists()
    data=load(lock) if locked else {'releases':{},'excluded':{}}
    names=load(ROOT/'projects.txt').splitlines()
    if len(set(names))!=100:raise RuntimeError('Expected 100 projects')
    def one(n):
        if locked and n not in data['releases']:return None
        try:return download(n,data['releases'][n] if locked else discover(n),cache)
        except Exception as ex:
            if locked:raise
            return str(type(ex).__name__)+': '+str(ex)[:120]
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(n,rec) in enumerate(zip(names,pool.map(one,names)),1):
            if isinstance(rec,str):data['excluded'][n]=rec;print(n,rec,flush=True)
            elif rec is not None:data['releases'][n]=rec
            if i%20==0:print('attempted',i,'ready',len(data['releases']),flush=True)
    if not locked:save(lock,data)
    print('complete',len(data['releases']),len(data['excluded']))

def panel(cache):
    for n,rec in load(ROOT/'panel.lock.json')['releases'].items():
        if not re.fullmatch('[a-z0-9.-]+',n):raise ValueError(n)
        raw=(cache/(n+'.bin')).read_bytes()
        if sha(raw)!=rec['metadata']:raise ValueError('Input changed: '+n)
        yield n,raw

def sources(cache,name):
    rec=load(ROOT/'panel.lock.json')['releases'][name]
    raw=(cache/(name+'.source')).read_bytes()
    if sha(raw)!=rec['source']['sha256']:raise ValueError('Source changed')
    total=0
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r|gz') as tf:
        for i,entry in enumerate(tf):
            total+=entry.size
            if total>128*MIB or i>25000:raise ValueError('Expansion cap')
            if not entry.isreg() or not entry.name.endswith('.py') or entry.size>1000000:continue
            f=entry.name.partition('/')[2]
            if not f or f.startswith('/') or '..' in f.split('/') or not f.isprintable() or chr(92) in f:continue
            yield f,tf.extractfile(entry).read()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('cache',type=Path);prepare(p.parse_args().cache)
