"""Optional: reconstruct fixtures from pinned public PyPI wheels, read as ZIP data only."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ghost import sites


def fetch(url):
    if urlparse(url).scheme != 'https' or urlparse(url).hostname not in {'pypi.org', 'files.pythonhosted.org'}:
        raise ValueError('Unexpected download host')
    with urllib.request.urlopen(url, timeout=35) as response:
        data = response.read(32 * 1024**2 + 1)
    if len(data) > 32 * 1024**2:
        raise ValueError('File size limit')
    return data


def discover(pkg, version):
    url = f'https://pypi.org/pypi/{pkg}/{version}/json'
    release = json.loads(fetch(url))
    eligible = [f for f in release['urls'] if f['filename'].endswith('none-any.whl')]
    f = min(eligible, key=lambda x: x['filename'])
    return dict(version=version, url=f['url'], sha256=f['digests']['sha256'], wheel=f['filename'])


def root_record(names):
    record, = [n for n in names if n.count('/') == 1 and n.endswith('.dist-info/RECORD')]
    return record


def inspect_wheel(entry, inspect_source):
    body = fetch(entry['url'])
    if hashlib.sha256(body).hexdigest() != entry['sha256']:
        raise ValueError('Artifact checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(body)) as wheel:
        if sum(f.file_size for f in wheel.infolist()) > 128 * 1024**2:
            raise ValueError('Uncompressed size limit')
        record = root_record(wheel.namelist())
        paths = [row[0] for row in csv.reader(io.StringIO(wheel.read(record).decode('utf-8')))]
        total = 0
        hits, errors = [], []
        if inspect_source:
            for path in sorted(wheel.namelist()):
                if not path.endswith('.py'):
                    continue
                total += 1
                try:
                    results = sites(wheel.read(path))
                except (SyntaxError, ValueError, UnicodeError) as exc:
                    errors.append(dict(path=path, kind=type(exc).__name__))
                    continue
                for line, narrow in results:
                    hits.append(dict(path=path, line=line, narrow=narrow))
        return paths, dict(files=total, errors=errors, broad=len(hits),
                           narrow=sum(h['narrow'] for h in hits), hits=hits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='new output directory')
    parser.add_argument('--discover', action='store_true', help='use PyPI metadata instead of the packaged lock')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        raise FileExistsError('Destination must be empty')
    panel = re.findall(r'^\|([a-z0-9]+)\|([0-9.]+)\|([0-9.]+)\|$',
                       (ROOT/'PROTOCOL.md').read_text('utf-8'), re.M)
    if len(panel) != 10:
        raise ValueError('Unexpected panel')
    lock = {} if args.discover else json.loads((ROOT/'data/lock.json').read_text('utf-8'))
    manifests, census = {}, {}
    for name, old, new in panel:
        manifests[name] = {}
        for label, version in [('old', old), ('new', new)]:
            if args.discover:
                lock.setdefault(name, {})[label] = discover(name, version)
            entry = lock[name][label]
            if entry['version'] != version:
                raise ValueError('Package/version mismatch')
            paths, report = inspect_wheel(entry, label == 'new')
            manifests[name][label] = paths
        census[name] = report
        print(name, len(manifests[name]['old']), len(paths), report['files'],
              len(report['errors']), report['broad'], report['narrow'], flush=True)
    for filename, data in [('lock', lock), ('manifests', manifests), ('census', census)]:
        (args.out/(filename+'.json')).write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
