"""Read supported source files as data. Never follows links, never runs anything."""
import os
import stat
from pathlib import Path

from .langs import LANGS

SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist', 'build', 'site-packages', '.tox'}
MAX_FILE = 2_000_000
MAX_TOTAL = 300_000_000


def language_for(name):
    low = name.lower()
    for code, module in LANGS.items():
        if low.endswith(module.EXTENSIONS):
            return code
    return None


def units(folder, languages):
    """Yield (language, relative path, bytes) for files of the requested languages."""
    root = Path(folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Not a directory')
    extra = {d for code in languages if code in LANGS for d in getattr(LANGS[code], 'SKIP_DIRS', ())}
    skip = SKIP_DIRS | extra
    total = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(n for n in dirs if n not in skip and not n.startswith('.')
                         and not (here / n).is_symlink() and not (here / n).is_junction())
        for n in sorted(names):
            p = here / n
            if n.startswith('.') or p.is_symlink():
                continue
            code = language_for(n)
            if code is None or code not in languages:
                continue
            rec = p.stat()
            if not stat.S_ISREG(rec.st_mode) or rec.st_size > MAX_FILE:
                continue
            total += rec.st_size
            if total > MAX_TOTAL:
                raise ValueError('Select a smaller source tree')
            yield code, p.relative_to(root).as_posix(), p.read_bytes()
