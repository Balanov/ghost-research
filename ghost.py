"""GHOST: inspect a Python directory locally. No third-party dependencies for scan."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / 'studies/GHOST-02'
CASE = ROOT / 'studies/GHOST-04'
PYTHON = [sys.executable, '-I', '-B']


def check_new(path):
    if path.exists() or path.is_symlink():
        raise ValueError('Choose a new output folder: ' + str(path))


def inspect_tree(folder, output, limit):
    check_new(output)
    if not folder.is_dir() or output.resolve().is_relative_to(folder.resolve()):
        raise ValueError('Select an existing source directory and a NEW output directory outside it.')
    if not 1 <= limit <= 100:
        raise ValueError('--limit must be between 1 and 100')
    # Preserve the published engine, its results and the needs_workload boundary.
    subprocess.run([*PYTHON, str(ENGINE/'ghost.py'), 'scan', str(folder), str(output),
                    '--limit', str(limit)], check=True, stdout=subprocess.PIPE)
    rows = json.loads((output/'sites.json').read_text('utf8'))
    stats = json.loads((output/'summary.json').read_text('utf8'))
    print('GHOST / static scan | {parsed}/{files} parsed | {sites} sites | '
          '{variants} variants | {previews} previews'.format(**stats))
    for row in rows[:limit]:
        print(f"  {row['path']}:{row['line']}  {row['function']}()  {row['family']}  {row['status']}")
    if stats['parse_errors']:
        print('Some files could not be parsed. See errors.json.')
    if not rows:
        print('No candidates under these rules. This is not a performance assessment.')
    else:
        print('Review sites.json and *.unverified.diff. No timings. No source changes.')
        print('Check side effects, exceptions and timing on a copy. Equal return values are not enough.')
        if any(row['family'] in ('loop', 'map') for row in rows):
            print('Moving or caching a call can drop writes, signals or locks. Preserve their count and order.')
    print('Report:', output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='action', required=True)
    scan = cmds.add_parser('scan', help='Read .py files without importing them; write candidate diffs')
    scan.add_argument('folder', type=Path)
    scan.add_argument('output', type=Path)
    scan.add_argument('--limit', type=int, default=12, help='max preview files, not max findings')
    demo = cmds.add_parser('demo', help='Fetch just the pinned Inflection source from PyPI and scan it')
    demo.add_argument('output', type=Path)
    demo.add_argument('--cache', type=Path, help='directory containing the pinned .tar.gz')
    cmds.add_parser('verify', help='Audit both recorded GHOST-04 runs offline; no fresh timings')
    repeat = cmds.add_parser('repeat', help='Time the fixed Inflection case (CPython 3.15.3 and Git)')
    repeat.add_argument('cache', type=Path)
    repeat.add_argument('output', type=Path)
    args = parser.parse_args()
    if sys.version_info < (3,12):
        parser.error('The CLI requires Python 3.12 or later.')
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    try:
        if args.action == 'scan':
            inspect_tree(args.folder, args.output, args.limit)
        elif args.action == 'demo':
            check_new(args.output)
            sys.path.insert(0,str(CASE))
            from field import get_source
            with tempfile.TemporaryDirectory(dir=ROOT.parent) as work:
                tmp = Path(work)
                cache = args.cache or tmp
                cache.mkdir(exist_ok=True, parents=True)
                inspect_tree(get_source(cache,tmp), args.output, 100)
        elif args.action == 'verify':
            for cycle in ('evidence','repeat'):
                print('GHOST-04 / '+cycle,flush=True)
                subprocess.run([*PYTHON,str(CASE/'audit.py'),str(CASE/cycle)],check=True)
        else:
            check_new(args.output)
            subprocess.run([*PYTHON,str(CASE/'field.py'),str(args.cache),str(args.output)],check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, 'GHOST: '+str(error)+chr(10))


if __name__ == '__main__':
    main()
