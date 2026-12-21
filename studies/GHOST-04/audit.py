"""Recount GHOST 04 from the small plain-text evidence. Offline, no target imports."""
from pathlib import Path
from statistics import median
import csv, hashlib, json, re, sys

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / 'protocol.json').read_text('utf8'))
CASES = list(SPEC['cases'])
N = SPEC['pairs_per_process']


def need(value, label):
    if not value:
        raise ValueError(label)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    return json.loads(p.read_text('utf8'))


def metrics(rows):
    pairs = [(int(r['base_ns']), int(r['patch_ns'])) for r in rows]
    return dict(base_ms=median(x for x, y in pairs)/1e6,
                patch_ms=median(y for x, y in pairs)/1e6,
                delta_ms=median(x-y for x, y in pairs)/1e6,
                saved=100*(1-median(y/x for x, y in pairs)),
                wins=sum(y < x for x, y in pairs), pairs=len(pairs))


def verdict(values):
    need(len(values) == SPEC['processes'], 'missing process')
    if min(values) >= SPEC['minimum_pct']:
        return 'pass'
    if max(values) <= -SPEC['minimum_pct']:
        return 'slower'
    return 'inconclusive'


def validate_block(rows):
    need(sorted(int(r['pair']) for r in rows) == list(range(1,N+1)), 'round IDs')
    for arm in ('base','patch'):
        need(sum(r['first']==arm for r in rows)==N//2,'AB / BA balance')
    hashes = set()
    for r in rows:
        need(min(int(r['base_ns']), int(r['patch_ns']))>0,'non-positive duration')
        need(re.fullmatch('[a-f0-9]{64}',r['base_sha']) and r['base_sha']==r['patch_sha'],'output mismatch')
        hashes.add(r['base_sha'])
    need(len(hashes)==1,'inconsistent outputs')


def audit(folder):
    manifest=read(folder/'integrity.json')
    for name, expected in manifest.items():
        p=(folder/name).resolve()
        need(p.is_relative_to(folder.resolve()) and sha(p.read_bytes())==expected,name)
    required = {'pairs.csv', 'context.json', 'tests.json', 'Inflection-LICENSE.txt',
                'scan/sites.json', 'scan/summary.json', 'scan/errors.json'}
    need(required <= manifest.keys(), 'missing receipts')
    need(read(folder/'scan/errors.json') == [], 'unexpected parse failures')
    ctx=read(folder/'context.json')
    need(ctx['spec']==sha((HERE/'protocol.json').read_bytes()),'changed protocol')
    need(ctx['runner']==sha((HERE/'field.py').read_bytes()),'changed measurement code')
    need(ctx['python']==SPEC['python'],'wrong Python')
    engine = {'ghost.py', 'ghostlab/miner.py', 'ghostlab/sources.py', 'ghostlab/__init__.py'}
    need(set(ctx['scanner']) == engine, 'missing scanner fingerprints')
    for name, digest in ctx['scanner'].items():
        path=(HERE.parent/'GHOST-02'/name).resolve()
        need(path.is_relative_to((HERE.parent/'GHOST-02').resolve()) and sha(path.read_bytes())==digest,'scanner changed')
    tests=read(folder/'tests.json'); scans=read(folder/'scan/sites.json'); stats=read(folder/'scan/summary.json')
    funcs={'base',*SPEC['functions']}
    need({s['function'] for s in scans}==funcs-{'base'} and len(scans)==stats['sites']==4,'scan')
    need(sum(len(s['variants']) for s in scans)==stats['variants']==18 and stats['previews']==4,'variants')
    need(stats['files']==stats['parsed']==4 and stats['parse_errors']==0,'source coverage')
    for s in scans:
        need(s['status']=='needs_workload' and 'scan/'+s['unverified_preview'] in manifest,'unknown patch')
    need(set(tests) == funcs, 'missing test variant')
    need(all(t['exit'] == 0 and t['passed'] == 455 for t in tests.values()), 'incomplete upstream suite')
    with (folder/'pairs.csv').open(encoding='utf8',newline='') as stream:
        rows=list(csv.DictReader(stream))
    need(len(rows)==(len(CASES)-1)*N*3+SPEC['cold_pairs'],'row count')
    report={}
    for key in CASES:
        series=[]; cold=key=='cold'; blocks=[0] if cold else [1,2,3]
        sample=[r for r in rows if r['case']==key]
        for i in blocks:
            block=[r for r in sample if int(r['worker'])==i]
            validate_block(block)
            need(all(r['base_sha']==ctx['cases'][key]['sha'] for r in block),'wrong output')
            series.append(metrics(block))
        report[key]=dict(**metrics(sample),workers=series,
                         verdict='descriptive' if cold else verdict([w['saved'] for w in series]))
    return dict(context=ctx, tests=tests, stats=stats, scan=scans, report=report)


if __name__=='__main__':
    doc=audit(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'evidence')
    print('Verified',doc['stats'],'upstream passes per implementation:',doc['tests']['base']['passed'])
    for key, r in doc['report'].items():
        print(key, 'n=',r['pairs'],'medians ms',round(r['base_ms'],4),round(r['patch_ms'],4),
              'median paired difference ms',round(r['delta_ms'],4),'saved %',round(r['saved'],2),
              'worker savings',[round(a['saved'],2) for a in r['workers']],r['wins'],'wins',r['verdict'])
