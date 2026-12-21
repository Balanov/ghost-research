"""Optional, untimed follow-up to GHOST-04. No third-party code in scan/verify.
This command only executes the two pinned Inflection modules, not a user's project.
"""
from pathlib import Path
import gzip, io, json, platform, re, sys, tempfile, zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import SPEC, need, read, sha


def trace(fn, words):
    """Count calls in a separate pass. A cache request need not compile a pattern."""
    targets = {re.sub.__code__: 're.sub', re._compile.__code__: 're._compile',
               re._compiler.compile.__code__: 're._compiler.compile'}
    calls = dict.fromkeys([*targets.values(), 'Pattern.sub'], 0)

    def observe(frame, event, arg):
        if event == 'call':
            key = targets.get(frame.f_code)
            if key:
                calls[key] += 1
        elif event == 'c_call' and arg.__name__ == 'sub' and isinstance(arg.__self__, re.Pattern):
            calls['Pattern.sub'] += 1

    previous = sys.getprofile()
    try:
        sys.setprofile(observe)
        result = [fn(word) for word in words]
    finally:
        sys.setprofile(previous)
    return result, calls


def observe_twice(fn):
    """Wrap the public function after import, separately from the internal trace."""
    from functools import wraps
    calls = []
    @wraps(fn)
    def counted(name):
        calls.append(name)
        return fn(name)
    need([counted('InstanceId'), counted('InstanceId')] == ['instance_id'] * 2, 'wrong value')
    return len(calls)


def run(cache):
    from field import SCAN, SOURCE, get_source, fetch, members, load, wire
    need(sys.implementation.name == 'cpython' and platform.python_version() == SPEC['python'], 'use CPython 3.15.3')
    sys.path.insert(0, str(SCAN))
    from ghostlab.miner import discover, patch
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as td:
        dest = Path(td)
        source = (get_source(cache, dest) / SOURCE).read_bytes()
        site, = [s for s in discover(source.decode()) if s.name == 'underscore']
        edit = site.variants['pattern_all']
        expected = HERE / 'evidence/scan/site-00004-pattern_all.unverified.diff'
        need(patch(SOURCE, source.decode(), edit).encode() == expected.read_bytes(), 'diff mismatch')
        need(sha(source) == '3f2dfceedae1d0ff7399c238e70da02eb0c0a658e2f649ad1abe6cec36374c3f', 'baseline')
        need(sha(edit.encode()) == 'b7678dcdbdb1f7edc3f1f5e66dc4721553d7799bff578505507bc381738845f0', 'variant')
        with zipfile.ZipFile(io.BytesIO(fetch(cache, SPEC['input']))) as z:
            data = gzip.decompress(z.read(SPEC['services']['ec2']))
        words = members(data)
        exp = read(HERE / 'evidence/context.json')['cases']['underscore']
        need(sha(wire(words)) == exp['input_sha'], 'wrong input')
        report = dict(python=platform.python_version(), names=len(words),
                      phase='post-hoc, untimed, after import and warm-up', output_sha=exp['sha'])
        report['decorated_calls'] = {}
        for variant, body in [('base', source), ('patch', edit.encode())]:
            target = dest / variant / SOURCE
            target.parent.mkdir(parents=True)
            target.write_bytes(body)
            fn = load(dest, variant).underscore
            fn('InstanceId')  # warm both expressions, outside the counter
            output, counts = trace(fn, words)
            need(sha(wire(output)) == exp['sha'], 'output mismatch')
            report[variant] = counts
            report['decorated_calls'][variant] = observe_twice(fn)
        return report


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('count_calls.py CACHE')
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
