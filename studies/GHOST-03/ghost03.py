"""Run GHOST-03 in a new directory. No project, interpreter or account is edited."""
import argparse,sys,subprocess,re,io,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from corpus import fetch,sha,prepare,load
PY='Python-3.15.3.tar.xz'
DIGEST='56662f9aa410e0477977b21dcda5f81884e5e0083c915e7259d2f4ccde4fb1a8'


def prepare_all(cache):
    prepare(cache);src=cache/PY
    buf=src.read_bytes() if src.exists() else fetch('https://www.python.org/ftp/python/3.15.3/'+PY,40*1024**2)
    if sha(buf)!=DIGEST:raise ValueError('CPython digest')
    if not src.exists():src.write_bytes(buf)
    prior=cache/'prior';prior.mkdir(exist_ok=True)
    for name,item in load(ROOT/'prior.lock.json').items():
        if not re.fullmatch('[a-zA-Z0-9_.-]+@[0-9a-zA-Z.-]+',name):raise ValueError('Input key')
        dst=prior/(name+'.bin')
        if dst.exists():raw=dst.read_bytes()
        else:
            wheel=fetch(item['url'],32*1024**2)
            if sha(wheel)!=item['sha256']:raise ValueError('Wheel digest')
            with zipfile.ZipFile(io.BytesIO(wheel)) as z:
                m,=[i for i in z.infolist() if i.filename.count('/')==1 and i.filename.endswith('.dist-info/METADATA')]
                if m.file_size>8*1024**2:raise ValueError('Excessive metadata')
                raw=z.read(m)
        if sha(raw)!=item['metadata_sha256']:raise ValueError('Metadata digest')
        if not dst.exists():dst.write_bytes(raw)


def run(script,*args):
    subprocess.run([sys.executable,'-I','-B',str(ROOT/script),*map(str,args)],check=True,timeout=1500)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(required=True,dest='cmd')
    commands.add_parser('verify',help='Check saved evidence offline, no downloads')
    p=commands.add_parser('prepare',help='Fetch locked data from python.org and PyPI');p.add_argument('cache',type=Path)
    p=commands.add_parser('run',help='Run the fixed cohort offline; output must not exist')
    p.add_argument('cache',type=Path);p.add_argument('out',type=Path)
    args=parser.parse_args()
    run('test_invent.py')
    if args.cmd=='verify':return run('verify.py')
    if sys.version_info[:4]!=(3,15,3,'final'):raise SystemExit('CPython 3.15.3 required')
    cache=args.cache.resolve()
    if args.cmd=='prepare':return prepare_all(cache)
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False);src=cache/PY
    run('cpython/matrix.py',src,out/'matrix','--third')
    run('cpython/challenger.py',src)
    run('benchmark.py',src,cache,out/'inventory')
    run('explore.py',cache,out/'discovery')
    run('fixture_probe.py',src,cache,out/'discovery',out/'fixture-evidence','--prior',cache/'prior')
    run('verify.py','--fresh',out,'--write')

if __name__=='__main__':main()
