"""One pinned field experiment. Do not point this runner at arbitrary code.
Read protocol.json before running. Fresh timings require Git and CPython 3.15.3.
The AWS SDK is read as data, never installed. No cloud credentials needed.
"""
from pathlib import Path, PurePosixPath
import csv, gzip, importlib.util, io, json, os, platform, random, re, shutil
import subprocess, sys, tarfile, tempfile, time, urllib.parse, urllib.request, zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit import SPEC, N, CASES, sha, need, read, audit

SCAN=HERE.parent/'GHOST-02'
FN=SPEC['functions']
SOURCE='inflection/__init__.py'
TARGET_SHA='1a29730d366e996aaacffb2f1f1cb9593dc38e2ddd30c91250c6dde09ea9b417'
PY=[sys.executable,'-I','-B','-S']


def save(p, data):
    p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+chr(10),encoding='utf8',newline=chr(10))


def fetch(cache, entry):
    name=entry['file']; url=entry['url']
    need(Path(name).name==name and name not in ('.','..') and ':' not in name,'cache name')
    need(url.startswith('https://files.pythonhosted.org/packages/') and 0<entry['size']<15_000_000,'unexpected source')
    p=cache/name
    if p.exists():
        need(not p.is_symlink() and p.is_file() and p.stat().st_size==entry['size'],'cache size')
        raw=p.read_bytes()
    else:
        with urllib.request.urlopen(url,timeout=60) as r:
            need(urllib.parse.urlsplit(r.url).hostname=='files.pythonhosted.org','unexpected redirect')
            raw=r.read(entry['size']+1)
    need(len(raw)==entry['size'] and sha(raw)==entry['sha256'],'digest: '+name)
    if not p.exists():
        with p.open('xb') as f: f.write(raw)
    return raw


def get_source(cache, dest):
    raw=fetch(cache,SPEC['target']); need(sha(raw)==TARGET_SHA,'source pin')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as z:
        items=z.getmembers();need(len(items)<120,'archive size')
        for f in items:
            path=PurePosixPath(f.name)
            need(path.parts[0]=='inflection-0.5.1' and '..' not in path.parts and chr(92) not in f.name and ':' not in f.name,'path')
            need((f.isdir() or f.isfile()) and f.size<2_000_000,'archive member')
        z.extractall(dest,filter='data')
    return dest/'inflection-0.5.1'


def test_deps(cache, vendor):
    vendor.mkdir()
    for spec in SPEC['test_only']:
        with zipfile.ZipFile(io.BytesIO(fetch(cache,spec))) as z:
            need(sum(f.file_size for f in z.infolist())<30_000_000,'oversize test wheel')
            for f in z.infolist():
                p=PurePosixPath(f.filename)
                need(not p.is_absolute() and '..' not in p.parts and ':' not in f.filename and chr(92) not in f.filename,'wheel path')
                if f.filename.endswith('.py') or '.dist-info/' in f.filename:
                    z.extract(f,vendor)


def call(args, **kw):
    return subprocess.run([*map(str,args)],check=True,timeout=180,**kw)


def prepare(cache, tmp, out):
    src=get_source(cache,tmp);scan=out/'scan'
    call([*PY,SCAN/'ghost.py','scan',src,scan,'--limit',100])
    sites=read(scan/'sites.json'); need(len(sites)==4 and {s['function'] for s in sites}==set(FN),'new scan differs')
    shutil.copyfile(src/'LICENSE',out/'Inflection-LICENSE.txt')
    # Regenerate patches, never execute a user-supplied diff. Verify they equal
    # the unmodified scanner output, not hand-edited implementations.
    sys.path.insert(0,str(SCAN))
    from ghostlab.miner import discover, patch
    raw=(src/SOURCE).read_bytes()
    need(sha(raw)=='3f2dfceedae1d0ff7399c238e70da02eb0c0a658e2f649ad1abe6cec36374c3f','source code')
    text=raw.decode(); found={s.name:s for s in discover(text)}
    for name in ['base',*FN]:
        package=tmp/name/'inflection';package.mkdir(parents=True)
        shutil.copyfile(src/SOURCE,package/'__init__.py')
        shutil.copyfile(src/'test_inflection.py',tmp/name/'test_inflection.py')
        if name=='base':continue
        record=next(s for s in sites if s['function']==name)
        diff=scan/record['unverified_preview']; new=found[name].variants['pattern_all']
        need(diff.read_bytes()==patch(SOURCE,text,new).encode(),'preview differs')
        call(['git','-c','core.autocrlf=false','apply','--no-index','--whitespace=nowarn',diff],cwd=tmp/name)
        need((package/'__init__.py').read_bytes()==new.encode(),'applied diff mismatch')
    vendor=tmp/'vendor'; test_deps(cache,vendor)
    env=dict(os.environ,PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTEST_ADDOPTS='',PYTEST_PLUGINS='')
    code=("import sys;sys.path[:0]=sys.argv[1:3];import pytest,inflection;"
          "assert inflection.__file__.startswith(sys.argv[1]);"
          "raise SystemExit(pytest.main(['-q','--assert=plain','--noconftest','-p','no:cacheprovider','test_inflection.py']))")
    tests={}
    for name in ['base',*FN]:
        result=subprocess.run([*PY,'-c',code,str(tmp/name),str(vendor)],cwd=tmp/name,
                              capture_output=True,env=env,timeout=60)
        log=(result.stdout+result.stderr).decode('utf8',errors='replace')
        if result.returncode:raise ValueError('upstream '+name+': '+log[-1600:])
        match=re.search(r'([0-9]+) passed',log);need(match and 'skipped' not in log and 'failed' not in log,'pytest result')
        tests[name]={'passed':int(match[1]),'exit':result.returncode,'module_sha':sha((tmp/name/SOURCE).read_bytes()),'summary':log.strip().splitlines()[-1]}
        print(name,tests[name]['summary'],flush=True)
    save(out/'tests.json',tests)
    with zipfile.ZipFile(io.BytesIO(fetch(cache,SPEC['input']))) as z:
        for service, member in SPEC['services'].items():
            with gzip.GzipFile(fileobj=io.BytesIO(z.read(member))) as f: buf=f.read(18_000_001)
            need(len(buf)<=18_000_000,'schema size'); (tmp/(service+'.json')).write_bytes(buf)


def members(buf):
    return [k for s in json.loads(buf)['shapes'].values() if s.get('type')=='structure' for k in s.get('members',{})]


def wire(data):return json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()


def pipeline(buf,fn):
    return wire([fn(x) for x in members(buf)])


def load(root, name):
    spec=importlib.util.spec_from_file_location('inflection_'+name,root/name/SOURCE)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def orders(rng):
    v=['base','patch']*(N//2);rng.shuffle(v);return v


def pair(key,worker,i,first,measure):
    seq=['base','patch'] if first=='base' else ['patch','base']
    row=dict(case=key,worker=worker,pair=i,first=first)
    for arm in seq:
        ns,digest=measure(arm);row[arm+'_ns']=ns;row[arm+'_sha']=digest
    need(row['base_sha']==row['patch_sha'],'output drift')
    return row


def worker(tmp,n):
    rng=random.Random(SPEC['seeds'][n-1]);models={k:(tmp/(k+'.json')).read_bytes() for k in SPEC['services']}
    words=members(models['ec2']);base=load(tmp,'base');snake=[base.underscore(x) for x in words]
    labels=[base.humanize(x) for x in snake]
    batches={'underscore':words, 'camelize':snake, 'humanize':snake, 'parameterize':labels}
    functions={};meta={};plan=[]
    for key in CASES[:-1]:
        op=key if key in FN else 'underscore'; variant=load(tmp,op)
        fs={'base':getattr(base,op),'patch':getattr(variant,op)}
        if key.endswith('_json'):
            data=models[key.split('_')[0]]; size=len(members(data));raw=data
            tasks={a:(lambda f=fn,d=data:pipeline(d,f)) for a,fn in fs.items()}
        else:
            data=batches[key];size=len(data);raw=wire(data)
            tasks={a:(lambda f=fn,d=data:[f(x) for x in d]) for a,fn in fs.items()}
        functions[key]=tasks
        for _ in range(SPEC['warmups']):
            ref=tasks['base']();alt=tasks['patch']();need(ref==alt,'mismatch before timings')
        payload=ref if isinstance(ref,bytes) else wire(ref)
        meta[key]=dict(count=size,input_sha=sha(raw),input_bytes=len(raw),sha=sha(payload),output_bytes=len(payload))
        plan.extend((key,index,arm) for index,arm in enumerate(orders(rng),1))
    # Interleave tasks across blocks but never split a matched pair.
    rng.shuffle(plan);rows=[];tick=time.perf_counter_ns;idx={}
    for key,_,first in plan:
        idx[key]=idx.get(key,0)+1
        def measure(arm):
            task=functions[key][arm]
            start=tick();value=task();ns=tick()-start
            digest=sha(value if isinstance(value,bytes) else wire(value))
            need(digest==meta[key]['sha'],'changed value')
            return ns,digest
        rows.append(pair(key,n,idx[key],first,measure))
    save(tmp/f'worker-{n}.json',{'cases':meta,'rows':rows})


def cold(tmp):
    code=("import sys,time;sys.path.insert(0,sys.argv[1]);clock=time.perf_counter_ns;"
          "t=clock();import inflection;out=inflection.underscore('HTTPServerError');"
          "elapsed=clock()-t;assert out=='http_server_error';print(elapsed,out)")
    def call_once(arm):
        dr=tmp/('base' if arm=='base' else 'underscore')
        a,b=call([*PY,'-c',code,dr],capture_output=True).stdout.split()
        return int(a),sha(b)
    return [pair('cold',0,i,f,call_once) for i,f in enumerate(orders(random.Random(240704)),1)]


def run(cache, out):
    need(sys.implementation.name=='cpython' and platform.python_version()==SPEC['python'],'use CPython 3.15.3')
    need(shutil.which('git'),'Git required')
    cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='tr-',dir=out.parent) as dr:
        tmp=Path(dr);prepare(cache,tmp,out);meta=None;rows=[]
        for n in range(1,4):
            call([*PY,Path(__file__).resolve(),'_worker',tmp,n])
            block=read(tmp/f'worker-{n}.json')
            if meta is None:meta=block['cases']
            need(meta==block['cases'],'different inputs');rows+=block['rows'];print('worker',n,'done',flush=True)
        rows+=cold(tmp);meta['cold']=dict(count=1,sha=sha(b'http_server_error'),output_bytes=17)
        ctx=dict(cases=meta,python=platform.python_version(),os=platform.system(),release=platform.release(),
                 arch=platform.machine(),cpu=platform.processor(),logical_cpus=os.cpu_count(),
                 scanner={p.relative_to(SCAN).as_posix():sha(p.read_bytes()) for p in [SCAN/'ghost.py',SCAN/'ghostlab/miner.py',SCAN/'ghostlab/sources.py',SCAN/'ghostlab/__init__.py']},
                 runner=sha(Path(__file__).read_bytes()),spec=sha((HERE/'protocol.json').read_bytes()))
        save(out/'context.json',ctx)
        with (out/'pairs.csv').open('x',encoding='utf8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames='case worker pair first base_ns patch_ns base_sha patch_sha'.split(),lineterminator=chr(10))
            writer.writeheader();writer.writerows(rows)
    save(out/'integrity.json',{p.relative_to(out).as_posix():sha(p.read_bytes()) for p in sorted(out.rglob('*')) if p.is_file()})
    audit(out);call([*PY,HERE/'audit.py',out])


if __name__=='__main__':
    args=sys.argv[1:]
    if len(args)==3 and args[0]=='_worker':worker(Path(args[1]),int(args[2]))
    elif len(args)==2:run(*(Path(a).resolve() for a in args))
    else:raise SystemExit('field.py CACHE NEW_OUTPUT')
