"""Optional toolchains, used only to prove that a patched fixture still parses."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def toolchains():
    """Folder with optional portable toolchains: GHOST_TOOLCHAINS, beside the repository, or one level up."""
    for base in (ROOT.parent, ROOT.parent.parent):
        if (base / '.toolchains').is_dir():
            return base / '.toolchains'
    return Path(os.environ.get('GHOST_TOOLCHAINS', ROOT.parent / '.toolchains'))


def _run(cmd, **kw):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=kw.pop('timeout', 90), **kw)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout + r.stderr).decode('utf8', 'replace')


def _tool(patterns):
    root = toolchains()
    for pattern in patterns:
        hits = sorted(root.glob(pattern))
        if hits:
            return hits[0]
    return None


def compiles_with_javac(sources):
    """sources: {class name: Java source}. Returns None without a JDK in .toolchains."""
    exe = _tool(['jdk*/jdk-*/bin/javac.exe', 'jdk*/bin/javac.exe'])
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / (name + '.java')).write_text(text, encoding='utf8', newline='')
        return _run([str(exe), '-d', str(base / 'out'), '-encoding', 'UTF-8', '-nowarn',
                     *sorted(n + '.java' for n in sources)], cwd=str(base), timeout=300)


def compiles_with_dotnet(sources):
    """sources: {class name: C# source}. Returns None without a .NET SDK in .toolchains."""
    exe = _tool(['dotnet*/dotnet.exe'])
    if not exe:
        return None
    project = ('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework>'
               '<OutputType>Library</OutputType><Nullable>disable</Nullable><ImplicitUsings>disable</ImplicitUsings>'
               '<GenerateDocumentationFile>false</GenerateDocumentationFile></PropertyGroup></Project>')
    home = toolchains() / 'home'
    env = dict(os.environ, DOTNET_ROOT=str(exe.parent), DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1',
               DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1', DOTNET_CLI_HOME=str(home / 'dotnet'),
               NUGET_PACKAGES=str(home / 'nuget'))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / 'Fixtures.csproj').write_text(project, encoding='utf8')
        for name, text in sources.items():
            (base / (name + '.cs')).write_text(text, encoding='utf8', newline='')
        return _run([str(exe), 'build', 'Fixtures.csproj', '-nologo', '-v', 'q'], cwd=str(base), env=env,
                    timeout=600)


def typechecks_with_tsc(sources):
    """sources: {file name: TypeScript source}. Returns None without TypeScript in .toolchains."""
    node = shutil.which('node')
    shim = toolchains() / 'npm/node_modules/typescript/bin/tsc'
    if not node or not shim.is_file():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in sources.items():
            (base / name).write_text(text, encoding='utf8', newline='')
        return _run([node, str(shim), '--noEmit', '--strict', '--target', 'es2022', '--module', 'esnext',
                     *sorted(sources)], cwd=str(base), timeout=300)


def parses_with_node(source, suffix='.js'):
    exe = shutil.which('node')
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ('fixture' + suffix)
        path.write_text(source, encoding='utf8', newline='')
        return _run([exe, '--check', str(path)])


def compiles_with_go(sources, skip=()):
    """sources: {package directory: Go source}. Returns None without Go on PATH.

    Every source becomes its own package inside one temporary module, so two
    fixtures may declare the same function. Names in skip are not compiled.
    """
    exe = shutil.which('go')
    if not exe:
        return None
    home = toolchains() / 'home' / 'go'
    env = dict(os.environ, GOCACHE=str(home / 'cache'), GOMODCACHE=str(home / 'mod'), GOPATH=str(home / 'path'),
               GOFLAGS='-mod=mod', GOPROXY='off', GOTOOLCHAIN='local', CGO_ENABLED='0')
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / 'go.mod').write_text('module ghostfixtures\n\ngo 1.21\n', encoding='utf8')
        for name, text in sources.items():
            if name in skip:
                continue
            folder = base / name
            folder.mkdir()
            (folder / 'fixture.go').write_text(text, encoding='utf8', newline='')
        return _run([exe, 'build', './...'], cwd=str(base), env=env, timeout=600)


def parses_with_gofmt(source):
    exe = shutil.which('gofmt')
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'fixture.go'
        path.write_text(source, encoding='utf8', newline='')
        return _run([exe, '-e', str(path)])
