"""GHOST-02 command line; run with python -I -B ghost.py --help."""
import argparse, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ghostlab.sources import local_units,prepare
from ghostlab.miner import scan


def main():
    p=argparse.ArgumentParser(description='GHOST: generate performance hypotheses; confirm only on locked, reviewed workloads.')
    sp=p.add_subparsers(dest='mode',required=True)
    s=sp.add_parser('scan',help='Static analysis; do not import the target')
    s.add_argument('folder',type=Path);s.add_argument('out',type=Path);s.add_argument('--limit',type=int,default=12)
    f=sp.add_parser('prepare',help='Download verified sources and inputs')
    f.add_argument('data',type=Path)
    r=sp.add_parser('research',help='Run the full offline learning and confirmation cycle')
    r.add_argument('data',type=Path);r.add_argument('out',type=Path)
    c=sp.add_parser('_confirm',help='Internal: one bounded worker')
    for name in ['folder','project','choice','seed','out']:c.add_argument(name)
    auto=sp.add_parser('explore',help='Name-blind automatic kernel selection; never execute the target')
    auto.add_argument('data',type=Path);auto.add_argument('out',type=Path)
    auto.add_argument('--source',type=Path);auto.add_argument('--limit',type=int,default=20)
    a=p.parse_args()
    if a.mode=='explore':
        from ghostlab.auto import explore
        return explore(a.data,a.out,a.source,max(1,min(a.limit,100)))
    if a.mode=='prepare':prepare(a.data)
    elif a.mode=='scan':
        if a.out.resolve().is_relative_to(a.folder.resolve()):p.error('Choose an output directory outside the input')
        print(scan('local',local_units(a.folder),a.out,{},max(0,min(100,a.limit)))[0])
    elif a.mode=='research':
        from ghostlab.runner import research
        research(a.data.resolve(),a.out.resolve())
    else:
        from ghostlab.runner import worker
        worker(Path(a.folder),a.project,a.choice,int(a.seed),Path(a.out))

if __name__=='__main__':main()
