"""Fetch and authenticate wheel data without executing or installing it."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, hashlib, io, json, re, sys, zipfile
HERE = Path(__file__).resolve().parent
ORIG = HERE.parent/'clean'/'ghost-transfer'
sys.path.insert(0, str(ORIG))
from collect import discover, fetch


def sha(b):
    return hashlib.sha256(b).hexdigest()


def cohort():
    main = json.loads((ORIG/'data/lock.json').read_text(encoding='utf8'))
    panel = re.findall(r'^\|([a-z0-9-]+)\|([0-9.a-z]+)\|$', (HERE/'PROTOCOL.md').read_text(encoding='utf8'),re.M)
    if len(panel)!=20 or set(p for p,v in panel)&main.keys():
        raise ValueError('Incorrect cohort')
    return ([('original', name, obj['version'], obj) for name, record in main.items() for obj in record.values()]
            + [('new', name, version, None) for name,version in panel])


def collect_one(task, cache, lock):
    group, name, version, original = task
    tag = name+'@'+version
    entry = lock[tag] if lock is not None else (original or discover(name, version))
    if original and entry['sha256']!=original['sha256']:
        raise ValueError('Original digest changed for '+tag)
    blob=fetch(entry['url'])
    if sha(blob)!=entry['sha256']:
        raise ValueError('Wheel changed for '+tag)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        file, = [x for x in z.infolist() if x.filename.count('/')==1 and x.filename.endswith('.dist-info/METADATA')]
        if file.file_size>2**23:
            raise ValueError('Oversized metadata')
        raw=z.read(file)
    if lock is not None and sha(raw)!=entry['metadata_sha256']:
        raise ValueError('Record digest changed')
    (cache/(tag+'.bin')).write_bytes(raw)
    return tag,dict(group=group,version=version,wheel=entry['wheel'],url=entry['url'],sha256=entry['sha256'],metadata_sha256=sha(raw),size=len(raw))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('--initial',action='store_true',help='Create first lock, only if absent')
    args=p.parse_args()
    lockfile=HERE/'wheels.json'
    if args.initial and lockfile.exists():
        raise FileExistsError('Do not replace the locked evidence')
    lock=None if args.initial else json.loads(lockfile.read_text(encoding='utf8'))
    args.cache.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetched=dict(pool.map(lambda spec: collect_one(spec,args.cache,lock),cohort()))
    if lock is None:
        lockfile.write_text(json.dumps(fetched,indent=2)+'\n',encoding='utf8',newline='\n')
    elif fetched!=lock:
        raise ValueError('Lock mismatch')
    print('Authenticated METADATA:',len(fetched),'records;',sum(e['size'] for e in fetched.values()),'bytes')
