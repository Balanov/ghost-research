"""Exploratory control added after the original results. No external inputs."""
import argparse
import csv
from pathlib import Path
import random
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import calibrate, peak, timed
from ghost import METHODS, check
from analyze import paired


def fixtures():
    near = [(f'{i:04d}', i) for i in range(1024)]
    far = near[:]
    far[1], far[-1] = far[-1], far[1]
    keys = ['0000'] * 32 + ['0001'] * 96
    return near, far, keys


def summarize(path):
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 6 * 31:
        raise ValueError('Expected 186 observations')
    ratios = []
    for case in ('near','far'):
        ts = {}
        for method in METHODS:
            group = [r for r in rows if r['case']==case and r['method']==method]
            group.sort(key=lambda r: int(r['round']))
            if [int(r['round']) for r in group] != list(range(1,32)):
                raise ValueError('Unpaired rounds')
            ts[method] = [int(r['total_ns']) / int(r['loops']) / 1000 for r in group]
            print(case, method, 'Q1,median,Q3 (us):',
                  [round(q,4) for q in st.quantiles(ts[method],n=4,method='inclusive')],
                  'peak_bytes:', group[0]['peak_bytes'])
        print('eager/scan',paired(ts['eager'],ts['scan']), 'defer/scan', paired(ts['defer'],ts['scan']))
        ratios.append(paired(ts['eager'],ts['scan']))
    # Minimax penalty on the empirical two-by-two table, not on future workloads.
    print('best worst-case factor for a fixed choice:',
          min(max(max(1,r) for r in ratios), max(max(1,1/r) for r in ratios)))


def run(path):
    near, far, keys = fixtures()
    tasks = {'near':near, 'far':far}
    settings = {}
    for case, rows in tasks.items():
        for name, fn in METHODS.items():
            check(rows, keys, fn(rows, keys))
            settings[case, name] = calibrate(fn, rows, keys), peak(fn, rows, keys)
    order = list(settings)
    rng = random.Random(20261221)
    with path.open('x',encoding='utf-8',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow(['case','round','position','method','loops','total_ns','peak_bytes'])
        for block in range(1,32):
            rng.shuffle(order)
            for position, (case, method) in enumerate(order, 1):
                loops, memory = settings[case,method]
                elapsed = timed(METHODS[method],tasks[case],keys,loops)
                log.writerow([case,block,position,method,loops,elapsed,memory])
    summarize(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    parser.add_argument('--read',action='store_true',help='summarize existing CSV instead of measuring')
    args = parser.parse_args()
    (summarize if args.read else run)(args.csv)
