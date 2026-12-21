"""Offline integrity checks; --sources repeats a post hoc PyPI source count (network)."""
from pathlib import Path
import argparse
import ast
import csv
import hashlib
import io
import json
import statistics as st
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from analyze import analyze
from collect import fetch
from swap import summarize


def require(ok, why):
    if not ok:
        raise ValueError(why)


def recount(lock):
    totals = [0, 0, 0, 0]
    for pkg, pair in lock.items():
        entry = pair['new']
        raw = fetch(entry['url'])
        require(hashlib.sha256(raw).hexdigest() == entry['sha256'], 'Checksum: '+pkg)
        counts = [0, 0, 0, 0]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for member in z.namelist():
                if not member.endswith('.py'):
                    continue
                counts[0] += 1
                for n in ast.walk(ast.parse(z.read(member))):
                    if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Name) or n.func.id!='next':
                        continue
                    counts[1] += 1
                    if len(n.args)!=2 or n.keywords or not isinstance(n.args[0], ast.GeneratorExp):
                        continue
                    counts[2] += 1
                    gen = n.args[0]
                    if len(gen.generators)!=1:
                        continue
                    clause = gen.generators[0]
                    if len(clause.ifs)!=1 or clause.is_async or not isinstance(clause.target,ast.Name):
                        continue
                    condition = clause.ifs[0]
                    if isinstance(condition, ast.Compare) and len(condition.ops)==1 and isinstance(condition.ops[0], ast.Eq):
                        counts[3] += 1
        print(pkg,counts)
        totals = [a+b for a,b in zip(totals,counts)]
    print('files, next calls, generator/default, equality forms:', totals)
    require(totals == [1389,290,7,0], 'Recount changed')


def main(network=False):
    results = ROOT/'results'
    meta = json.loads((results/'environment.json').read_text('utf-8'))
    for name, digest in meta['sha256'].items():
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest, 'File changed: '+name)
    data = json.loads((ROOT/'data/manifests.json').read_text('utf-8'))
    census = json.loads((ROOT/'data/census.json').read_text('utf-8'))
    require(len(data)==10 and set(data)==set(census), 'Panel mismatch')
    require(all(v['new'][0]==v['old'][0] for v in data.values()), 'Different first key')
    require(sum(c['files'] for c in census.values())==1389 and not any(
        c['broad'] or c['narrow'] or c['errors'] for c in census.values()), 'Census changed')
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        path = Path(td)/'check.csv'
        table = analyze(results/'raw.csv', path)
        require(path.read_bytes()==(results/'summary.csv').read_bytes(), 'Summary differs from raw')
    for regime, wins, slows in [('all',10,0),('repeat',0,9),('single',0,10)]:
        group = [r for r in table if r['regime']==regime]
        require({r['package'] for r in group} == set(data), 'Missing package')
        require(sum(r['eager_over_scan']<=0.8 for r in group)==wins, 'Time threshold changed')
        require(sum(r['eager_over_scan']>1 for r in group)==slows, 'Slowdown count changed')
    summarize(results/'swap.csv')
    with (results/'swap.csv').open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    for case, numerator, denominator, reported in [('near','eager','scan',5.86),('far','scan','eager',34.78)]:
        by_round = {}
        for r in rows:
            if r['case']==case:
                by_round.setdefault(r['round'],{})[r['method']] = int(r['total_ns'])/int(r['loops'])
        require(round(st.median(v[numerator]/v[denominator] for v in by_round.values()),2)==reported,
                'Headline differs from observations')
    if network:
        recount(json.loads((ROOT/'data/lock.json').read_text('utf-8')))
    print('OK: recorded files, 32 main cases, 2 exploratory cases, paired ratios and threshold counts')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sources',action='store_true')
    main(ap.parse_args().sources)
