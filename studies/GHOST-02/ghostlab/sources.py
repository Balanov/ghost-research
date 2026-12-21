"""Read locked distributions as data only. Never execute archive contents here."""
import hashlib, json, tarfile, zipfile, urllib.request, re, io, stat
from pathlib import Path
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
PYHASH = '56662f9aa410e0477977b21dcda5f81884e5e0083c915e7259d2f4ccde4fb1a8'
PROJECTS = {'django':'5.2.7','pandas':'2.2.3','pip':'24.3.1','setuptools':'75.3.0','pygments':'2.18.0'}


def sha(data): return hashlib.sha256(data).hexdigest()

def load(path): return json.loads(Path(path).read_text('utf8'))

def save(path,obj): Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')


def fetch(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname not in ('pypi.org','files.pythonhosted.org','www.python.org'):
        raise ValueError('Not a distribution URL')
    with urllib.request.urlopen(url,timeout=45) as stream:
        data=stream.read(64*1024*1024+1)
    if len(data)>64*1024*1024:raise ValueError('File limit')
    return data


def discover(name,version,sdist=False):
    items=json.loads(fetch(f'https://pypi.org/pypi/{name}/{version}/json'))['urls']
    choices=[a for a in items if a['filename'].endswith('.tar.gz' if sdist else '.whl')]
    item=min(choices,key=lambda x:(not x['filename'].endswith('none-any.whl'),x['filename']))
    return dict(version=version,url=item['url'],sha256=item['digests']['sha256'],filename=item['filename'])


def getblob(folder,entry):
    dest=folder/entry['filename']
    if dest.name!=entry['filename']:raise ValueError('Bad cache key')
    data=dest.read_bytes() if dest.exists() else fetch(entry['url'])
    if sha(data)!=entry['sha256']:raise ValueError('Digest mismatch: '+dest.name)
    if not dest.exists():dest.write_bytes(data)
    return data


def prepare(folder,initial=False,old_cache=None):
    folder=Path(folder); folder.mkdir(exist_ok=True,parents=True)
    for d in ('sources','inputs'): (folder/d).mkdir(exist_ok=True)
    path=ROOT/'sources.lock.json'
    if initial:
        if path.exists():raise ValueError('Initial lock exists')
        sources={'cpython':dict(version='3.15.3',url='https://www.python.org/ftp/python/3.15.3/Python-3.15.3.tar.xz',filename='Python-3.15.3.tar.xz',sha256=PYHASH)}
        for n,v in PROJECTS.items():sources[n]=discover(n,v,n=='pandas')
        panel=load(ROOT/'reproduction/extension/wheels.json')
        for rec in panel.values():rec['filename']=rec.pop('wheel')
        for n,v in re.findall(r'^([a-z-]+)==([0-9.]+)$',(ROOT/'PROTOCOL.md').read_text('utf8'),re.M):
            panel[n+'@'+v]=dict(group='external',**discover(n,v))
    else:
        doc=load(path);sources=doc['sources'];panel=doc['panel']
    if len(panel)!=52 or len(sources)!=6:raise ValueError('Incomplete lock')
    def grab_source(key):
        getblob(folder/'sources',sources[key])
    def grab_input(pair):
        tag,entry=pair
        if not re.fullmatch('[a-zA-Z0-9_.-]+@[a-zA-Z0-9_.-]+',tag):raise ValueError('Unsafe key')
        dst=folder/'inputs'/(tag+'.bin')
        old=Path(old_cache)/dst.name if old_cache else None
        if dst.exists():data=dst.read_bytes()
        elif old and old.exists() and entry['group']!='external':data=old.read_bytes()
        else:
            data=fetch(entry['url'])
            if sha(data)!=entry['sha256']:raise ValueError('Wrong wheel')
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                info,=[f for f in z.infolist() if f.filename.endswith('.dist-info/METADATA') and f.filename.count('/')==1]
                if info.file_size>8*1024**2:raise ValueError('Metadata limit')
                data=z.read(info)
        if initial and entry['group']=='external':entry.update(metadata_sha256=sha(data),size=len(data))
        if sha(data)!=entry['metadata_sha256']:raise ValueError('Wrong input digest')
        if not dst.exists():dst.write_bytes(data)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(grab_source,sources));list(pool.map(grab_input,panel.items()))
    if initial:save(path,dict(sources=sources,panel=panel))
    print('Verified:',len(sources),'source distributions;',len(panel),'METADATA inputs')


def source_units(folder,project,entry):
    """Read only .py entries under a bounded total size. No extraction or import."""
    f=Path(folder)/'sources'/entry['filename']
    if sha(f.read_bytes())!=entry['sha256']:raise ValueError('Source digest mismatch')
    if project=='cpython' and entry['sha256']!=PYHASH:raise ValueError('Unexpected interpreter source')
    total=0
    def ok(name,size):
        nonlocal total
        if not name.endswith('.py') or name.startswith('/') or '..' in name.split('/') or size>2_000_000:return False
        total+=size
        if total>200_000_000:raise ValueError('Source text limit')
        return True
    if f.suffix=='.whl':
        with zipfile.ZipFile(f) as z:
            for item in z.infolist():
                if ok(item.filename,item.file_size):yield item.filename,z.read(item)
    else:
        with tarfile.open(f,'r:*') as t:
            for item in t:
                name=item.name.partition('/')[2]
                if project=='cpython' and not name.startswith('Lib/'):continue
                if item.isreg() and ok(name,item.size):yield name,t.extractfile(item).read()


def local_units(folder):
    """Read-only walk that never traverses directory links or environments."""
    import os
    root=Path(folder).resolve(strict=True)
    if not root.is_dir():raise ValueError('Not a directory')
    skip={'.git','.venv','venv','node_modules','__pycache__','dist','build','site-packages','.tox'}
    total=0
    for current,dirs,names in os.walk(root,followlinks=False):
        here=Path(current)
        dirs[:]=sorted(n for n in dirs if n not in skip and not n.startswith('.') and not (here/n).is_symlink() and not (here/n).is_junction())
        for n in sorted(names):
            p=here/n
            if n.startswith('.') or not n.endswith('.py') or p.is_symlink():continue
            rec=p.stat()
            if not stat.S_ISREG(rec.st_mode) or rec.st_size>2_000_000:continue
            total+=rec.st_size
            if total>300_000_000:raise ValueError('Select a smaller source tree')
            yield p.relative_to(root).as_posix(),p.read_bytes()
