"""Self-contained evidence audit. No network access. Run with CPython 3.13."""
import sys,hashlib,json,csv,subprocess,tempfile,statistics as st
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
X=ROOT/'extension'
BASE=ROOT/'clean'/'ghost-transfer'

def read(p):return json.loads(p.read_text(encoding='utf8'))
def rows(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(script,*args):
    proc=subprocess.run([sys.executable,'-I','-B',str(script),*args],capture_output=True)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout+proc.stderr);proc.check_returncode()
    print('OK:',script.name)

def main():
    require(sys.version_info[:2]==(3,13),'Use CPython 3.13')
    run(BASE/'test_ghost.py');run(BASE/'verify.py');run(X/'test_extension.py');run(ROOT/'demo.py')
    # Recompute the audit in an isolated copy. The archived data stay read-only.
    import shutil
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        sandbox=Path(d)
        shutil.copytree(ROOT/'clean',sandbox/'clean')
        (sandbox/'audit').mkdir()
        shutil.copyfile(ROOT/'audit/compare.py',sandbox/'audit/compare.py')
        run(sandbox/'audit/compare.py')
        for f in ['paper-vs-rerun.csv','all-timings.csv']:
            require(rows(sandbox/'audit'/f)==rows(ROOT/'audit'/f),'Audit discrepancy '+f)
    group=[];inputs=None
    for name in ('results','repeat2','repeat3'):
        folder=X/name
        for label,h in read(folder/'protocol.json')['sha256'].items():
            require(hashlib.sha256((X/label).read_bytes()).hexdigest()==h,'Code changed: '+label)
        info=rows(folder/'inputs.csv')
        if inputs is None:inputs=info
        require(inputs==info and len(info)==119,'Input changes')
        obs=rows(folder/'observations.csv');require(len(obs)==8490,'Bad length')
        values=defaultdict(dict)
        for row in obs:
            if row['panel']=='new' and row['scope']=='pipeline':
                token=(row['case'],int(row['round']))
                require(row['variant'] not in values[token],'Duplicate method')
                values[token][row['variant']]=int(row['elapsed_ns'])/int(row['loops'])
        require(len(values)==300,'Need 20 x 15 pairs')
        per={}
        for n,i in values:
            if i!=1:continue
            per[n]=st.median(values[n,j]['cached']/values[n,j]['stdlib'] for j in range(1,16))
        require(len(per)==20,'Missing cases')
        group.append(per)
        print(name,'median % saved:',round(100*(1-st.median(per.values())),2),'wins',sum(v<=.8 for v in per.values()))
        with tempfile.TemporaryDirectory(dir=ROOT) as td:
            for f in ['inputs.csv','observations.csv']:shutil.copyfile(folder/f,Path(td)/f)
            run(X/'summarize.py',td)
            require(read(Path(td)/'report.json')==read(folder/'report.json'),'Summary changed')
    c=[sum(int(r[f]) for r in inputs if r['panel']=='new') for f in ['get_all_stock','get_all_cached']]
    require(c==[618,68],'Calls differ')
    for r in rows(X/'stability.csv'):
        require(all(abs(float(r['ratio'+str(i+1)])-g[r['package']])<1e-12 for i,g in enumerate(group)),'Ratio mismatch')
    same=sum(all(g[k]<=.8 for g in group) for k in group[0])
    require(same==16,'Different stable cases')
    print('OK:',same,'stable releases;',c,'get_all calls; 101 article checks; 3 x 8490 extension timings')

if __name__=='__main__':main()
