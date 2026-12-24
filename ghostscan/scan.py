"""Write a GHOST report for one language, with the published files and fields."""
import hashlib
import json
from pathlib import Path

from .core import LexError, StructureError, patch


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                    encoding='utf8', newline='\n')


def decode(raw):
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('encoding')


def scan_language(module, units, out, limit):
    """Scan (relative path, bytes) pairs of one language. The report folder must not exist."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    stats = dict(project='local', files=0, parsed=0, parse_errors=0, sites=0, variants=0, previews=0)
    records = []
    failures = []
    for path, raw in units:
        stats['files'] += 1
        try:
            src = decode(raw)
            sites = module.discover(src, path)
        except (LexError, StructureError, UnicodeError, ValueError) as exc:
            stats['parse_errors'] += 1
            failures.append([path, type(exc).__name__])
            continue
        except Exception as exc:
            # A defect in a pack must not end the whole scan. The file is reported as an
            # internal error, which is different from a file the scanner cannot read.
            stats['parse_errors'] += 1
            failures.append([path, 'InternalError:' + type(exc).__name__])
            continue
        stats['parsed'] += 1
        for site in sites:
            ident = 'site-%05d' % (len(records) + 1)
            record = dict(project='local', id=ident, path=path, sha256=sha(raw), function=site.name,
                          line=site.line, family=site.family, reason=site.reason,
                          variants=list(site.variants), status='needs_workload',
                          language=module.LANGUAGE)
            records.append(record)
            stats['sites'] += 1
            stats['variants'] += len(site.variants)
            if stats['previews'] < limit:
                method = next(iter(site.variants))
                filename = ident + '-' + method + '.unverified.diff'
                (out / filename).write_text(patch(path, src, site.variants[method]),
                                            encoding='utf8', newline='\n')
                record['unverified_preview'] = filename
                stats['previews'] += 1
    save(out / 'sites.json', records)
    save(out / 'summary.json', stats)
    save(out / 'errors.json', failures)
    return stats, records
