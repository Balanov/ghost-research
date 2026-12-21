"""Summarize raw paired wall times. All ratio columns are times, not throughputs."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import statistics as st


def paired(a, b):
    if not a or len(a) != len(b):
        raise ValueError('Mismatched pairs')
    return st.median(x/y for x, y in zip(a, b))


def analyze(path, out):
    data = defaultdict(dict)
    metadata = {}
    with path.open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            key = (r['package'], r['regime'])
            obs = (int(r['round']), r['method'])
            if obs in data[key]:
                raise ValueError('Duplicate observation')
            values = tuple(int(r[x]) for x in ('rows','probes','peak_bytes','loops'))
            if metadata.setdefault((key, obs[1]), values) != values or int(r['total_ns']) <= 0:
                raise ValueError('Invalid metadata or timing')
            data[key][obs] = int(r['total_ns']) / int(r['loops'])
    regimes = ('all','single','repeat','first','last')
    methods = ('scan','eager','defer')
    if len(data) != 32:
        raise ValueError('Expected 32 tasks')
    records = []
    for key in sorted(data):
        if set(data[key]) != {(i, m) for i in range(1,16) for m in methods}:
            raise ValueError('Unpaired round')
        nr, nq, _, _ = metadata[key, 'scan']
        row = dict(package=key[0], regime=key[1], rows=nr, probes=nq)
        times = {m: [data[key][i,m] for i in range(1,16)] for m in methods}
        for m in methods:
            tt = times[m]
            q1, med, q3 = st.quantiles(tt, n=4, method='inclusive')
            row[m+'_us'] = round(med/1000, 6)
            row[m+'_q1_us'] = round(q1/1000, 6)
            row[m+'_q3_us'] = round(q3/1000, 6)
            row[m+'_bytes'] = metadata[key, m][2]
        for a,b in [('eager','scan'),('defer','scan'),('defer','eager')]:
            row[a+'_over_'+b] = round(paired(times[a], times[b]), 9)
        records.append(row)
    with out.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(records)
    for regime in regimes:
        group = [r for r in records if r['regime']==regime]
        print(regime, 'tasks', len(group))
        for col in ('eager_over_scan','defer_over_scan','defer_over_eager'):
            vals = [r[col] for r in group]
            print(' ', col, 'median', round(st.median(vals),5), 'wins>=20%', sum(v<=0.8 for v in vals),
                  'slower', sum(v>1 for v in vals))
    return records


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw', type=Path)
    ap.add_argument('summary', type=Path)
    args = ap.parse_args()
    analyze(args.raw, args.summary)
