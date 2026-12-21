"""Offline, single-process microbenchmark. The output path must not exist."""
import argparse
import csv
import gc
import hashlib
import json
from pathlib import Path
import platform
import random
import statistics
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ghost import METHODS, cases, check
from analyze import analyze

SEED = 20261220
TRIALS = 15


def timed(fn, rows, keys, n):
    start = time.perf_counter_ns()
    for _ in range(n):
        fn(rows, keys)
    return time.perf_counter_ns() - start


def calibrate(fn, rows, keys):
    n = 1
    while True:
        dt = timed(fn, rows, keys, n)
        if dt >= 2000000 or n >= 50000:
            return max(1, min(50000, round(n * 4000000 / max(dt, 1))))
        n = min(50000, n * 4)


def peak(fn, rows, keys):
    peaks = []
    for _ in range(3):
        gc.collect()
        tracemalloc.start()
        try:
            result = fn(rows, keys)
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
        check(rows, keys, result)
    return int(statistics.median(peaks))


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    names = ['PROTOCOL.md', 'ghost.py', 'collect.py', 'bench.py', 'analyze.py',
             'data/manifests.json', 'data/lock.json', 'data/census.json']
    meta = dict(python=platform.python_version(), implementation=platform.python_implementation(),
                system=platform.system(), release=platform.release(), machine=platform.machine(),
                cpu=platform.processor(), seed=SEED, trials=TRIALS, clock='perf_counter_ns',
                sha256={f: hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in names})
    (out/'environment.json').write_text(json.dumps(meta, indent=2)+'\n', encoding='utf-8')
    data = json.loads((ROOT/'data/manifests.json').read_text('utf-8'))
    tasks = cases(data)
    rng = random.Random(SEED)
    order = list(tasks)
    rng.shuffle(order)
    metrics = {}
    for name in order:
        rows, keys = tasks[name]
        for method, fn in METHODS.items():
            check(rows, keys, fn(rows, keys))
            metrics[name, method] = (calibrate(fn, rows, keys), peak(fn, rows, keys))
    with (out/'raw.csv').open('w', encoding='utf-8', newline='') as file:
        log = csv.writer(file, lineterminator='\n')
        log.writerow(['package','regime','rows','probes','round','position','method','loops','total_ns','peak_bytes'])
        for block in range(1, TRIALS+1):
            rng.shuffle(order)
            for name in order:
                rows, keys = tasks[name]
                methods = list(METHODS)
                rng.shuffle(methods)
                for pos, method in enumerate(methods, 1):
                    loops, extra = metrics[name, method]
                    dt = timed(METHODS[method], rows, keys, loops)
                    log.writerow([*name,len(rows),len(keys),block,pos,method,loops,dt,extra])
    analyze(out/'raw.csv', out/'summary.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    run(parser.parse_args().out)
