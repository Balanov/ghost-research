"""GHOST: inspect a source tree locally. No third-party dependencies for scan."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / 'studies/GHOST-02'
CASE = ROOT / 'studies/GHOST-04'
PYTHON = [sys.executable, '-I', '-B']
FIELDS = ('files', 'parsed', 'parse_errors', 'sites', 'variants', 'previews')

sys.path.insert(0, str(ROOT))
from ghostscan.langs import LANGS
from ghostscan.scan import save, scan_language
from ghostscan.walk import units


def check_new(path):
    if path.exists() or path.is_symlink():
        raise ValueError('Choose a new output folder: ' + str(path))


def inspect_tree(folder, output, limit, lang='auto'):
    check_new(output)
    if not folder.is_dir() or output.resolve().is_relative_to(folder.resolve()):
        raise ValueError('Select an existing source directory and a NEW output directory outside it.')
    if not 1 <= limit <= 100:
        raise ValueError('--limit must be between 1 and 100')
    if lang == 'typescript':
        lang = 'javascript'  # the JavaScript pack reads .ts files as well
    if lang != 'auto' and lang != 'python' and lang not in LANGS:
        raise ValueError('Unknown language: ' + lang)
    wanted = set(LANGS) if lang == 'auto' else ({lang} if lang in LANGS else set())
    found = list(units(folder, wanted))
    rows, errors = [], []
    stats = dict(project='local', languages={}, **{key: 0 for key in FIELDS})
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as work:
        tmp = Path(work)
        parts = []
        if lang in ('auto', 'python'):
            # Preserve the published engine, its results and the needs_workload boundary.
            part = tmp / 'python'
            subprocess.run([*PYTHON, str(ENGINE / 'ghost.py'), 'scan', str(folder), str(part),
                            '--limit', str(limit)], check=True, stdout=subprocess.PIPE)
            parts.append(('python', part))
        for code in sorted({code for code, _, _ in found}):
            part = tmp / code
            scan_language(LANGS[code], [(rel, raw) for c, rel, raw in found if c == code], part, limit)
            parts.append((code, part))
        for code, part in parts:
            for row in json.loads((part / 'sites.json').read_text('utf8')):
                ident = 'site-%05d' % (len(rows) + 1)
                preview = row.pop('unverified_preview', None)
                if preview:
                    row['unverified_preview'] = (part, preview, ident + '-' + preview.split('-', 2)[2])
                row['id'] = ident
                row['language'] = code
                rows.append(row)
            errors.extend(json.loads((part / 'errors.json').read_text('utf8')))
            part_stats = json.loads((part / 'summary.json').read_text('utf8'))
            for key in FIELDS:
                stats[key] += part_stats[key]
            stats['languages'][code] = {key: part_stats[key] for key in FIELDS}
        output.mkdir(parents=True, exist_ok=False)
        for row in rows:
            if 'unverified_preview' in row:
                part, old, new = row['unverified_preview']
                shutil.copyfile(part / old, output / new)
                row['unverified_preview'] = new
        save(output / 'sites.json', rows)
        save(output / 'summary.json', stats)
        save(output / 'errors.json', errors)
    print('GHOST / static scan | {parsed}/{files} parsed | {sites} sites | '
          '{variants} variants | {previews} previews'.format(**stats))
    for code in sorted(stats['languages']):
        part = stats['languages'][code]
        print('  {0}: {1} files, {2} sites'.format(code, part['files'], part['sites']))
    shown = {}
    for row in rows:
        if shown.get(row['language'], 0) < limit:
            shown[row['language']] = shown.get(row['language'], 0) + 1
            print(f"  {row['path']}:{row['line']}  {row['function']}()  {row['family']}  {row['status']}")
    if stats['parse_errors']:
        print('Some files could not be parsed. See errors.json.')
    if not rows:
        print('No candidates under these rules. This is not a performance assessment.')
    else:
        print('Review sites.json and *.unverified.diff. No timings. No source changes.')
        print('Check side effects, exceptions and timing on a copy. Equal return values are not enough.')
        if any(row['family'] in ('loop', 'map', 'invariant') for row in rows):
            print('Moving or caching a call can drop writes, signals or locks. Preserve their count and order.')
    print('Report:', output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='action', required=True)
    scan = cmds.add_parser('scan', help='Read source files without importing them; write candidate diffs')
    scan.add_argument('folder', type=Path)
    scan.add_argument('output', type=Path)
    scan.add_argument('--limit', type=int, default=12, help='max preview files per language, not max findings')
    scan.add_argument('--lang', default='auto',
                      help='auto, python, typescript or a code from the langs command')
    demo = cmds.add_parser('demo', help='Fetch just the pinned Inflection source from PyPI and scan it')
    demo.add_argument('output', type=Path)
    demo.add_argument('--cache', type=Path, help='directory containing the pinned .tar.gz')
    cmds.add_parser('verify', help='Audit both recorded GHOST-04 runs offline; no fresh timings')
    repeat = cmds.add_parser('repeat', help='Time the fixed Inflection case (CPython 3.15.3 and Git)')
    repeat.add_argument('cache', type=Path)
    repeat.add_argument('output', type=Path)
    cmds.add_parser('langs', help='List the languages scan understands')
    args = parser.parse_args()
    if sys.version_info < (3,12):
        parser.error('The CLI requires Python 3.12 or later.')
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    try:
        if args.action == 'scan':
            inspect_tree(args.folder, args.output, args.limit, args.lang)
        elif args.action == 'demo':
            check_new(args.output)
            sys.path.insert(0,str(CASE))
            from field import get_source
            with tempfile.TemporaryDirectory(dir=ROOT.parent) as work:
                tmp = Path(work)
                cache = args.cache or tmp
                cache.mkdir(exist_ok=True, parents=True)
                inspect_tree(get_source(cache,tmp), args.output, 100, 'python')
        elif args.action == 'verify':
            for cycle in ('evidence','repeat'):
                print('GHOST-04 / '+cycle,flush=True)
                subprocess.run([*PYTHON,str(CASE/'audit.py'),str(CASE/cycle)],check=True)
        elif args.action == 'langs':
            print('python | .py | regex, map, loop | published engine in studies/GHOST-02')
            for code in sorted(LANGS):
                module = LANGS[code]
                print('{0} | {1} | {2}'.format(code, ' '.join(module.EXTENSIONS), ', '.join(module.FAMILIES)))
        else:
            check_new(args.output)
            subprocess.run([*PYTHON,str(CASE/'field.py'),str(args.cache),str(args.output)],check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, 'GHOST: '+str(error)+chr(10))


if __name__ == '__main__':
    main()
