"""Produce a small, portable view of the evidence and a release-level stability table."""
import json, csv, hashlib, statistics as st
from pathlib import Path
R=Path(__file__).resolve().parent
X=R/'extension'
paths=[X/n for n in ('results','repeat2','repeat3')]

def read(p):return json.loads(p.read_text(encoding='utf8'))

def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def select(obj,group,scope):return {r['case']:r for r in obj['rows'] if r['panel']==group and r['scope']==scope}

def generate():
    a=read(R/'audit/audit.json');trials=[read(p/'report.json') for p in paths]
    assert not a['mismatches'] and a['checks']==101 and not a['threshold_changes']
    assert len({(p/'inputs.csv').read_bytes() for p in paths})==1
    for p in paths:
        for f,sha in read(p/'protocol.json')['sha256'].items():assert hashlib.sha256((X/f).read_bytes()).hexdigest()==sha
        for name,n in [('observations',8490),('inputs',119),('summary',164)]:
            assert len(list(csv.DictReader((p/(name+'.csv')).open(encoding='utf8'))))==n
    rows=[]
    for name,first in select(trials[0],'new','pipeline').items():
        cases=[select(t,'new','pipeline')[name] for t in trials]
        ratios=[c['ratio'] for c in cases]
        rows.append(dict(package=name,stock_us=first['stdlib_us'],cached_us=first['cached_us'],calls=int(first['stock_calls']),
                kept=int(first['cached_calls']),ratio1=ratios[0],ratio2=ratios[1],ratio3=ratios[2],
                stable20=max(ratios)<=.8,peak_ratio=first['peak_ratio'],paired_q1=first['q1'],paired_q3=first['q3']))
    rows.sort(key=lambda row:row['ratio1'])
    assert len(rows)==20
    print('Calls from per-case input:',sum(d['calls'] for d in rows),sum(d['kept'] for d in rows))
    print('Group median saving in us (difference of per-case medians)',st.median(x['stock_us']-x['cached_us'] for x in rows))
    print('Matched>=20%:',sum(r['stable20'] for r in rows))
    print('Same new panel, 3 processes:',[(round((1-st.median(r['ratio'+str(i)] for r in rows))*100,2),sum(r['ratio'+str(i)]<=.8 for r in rows)) for i in range(1,4)])
    with (X/'stability.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    info=dict(panel=rows,groups=[g['groups'] for g in trials],swap=select(trials[0],'swap','lookup'),
              synthetic=select(trials[0],'synthetic','pipeline'),old=a['facts'][0],new=a['facts'][1],
              timing=[{k:v for k,v in o.items() if k in ('near','far')} for o in (a['archive'],a['rerun'])],
              cells=list(csv.DictReader((R/'audit/paper-vs-rerun.csv').open(encoding='utf-8'))))
    write(R/'audit/interactive.json',info)
    print('requests/all: defer vs scan',a['archive']['requests/all']['ds'],a['rerun']['requests/all']['ds'])
    print('first change',(info['new']['near']/info['old']['near']-1)*100,'far change',(info['new']['far']/info['old']['far']-1)*100)
    for name,r in info['swap'].items():print(name,r['vs_scan'],r['vs_eager'],r['memo_bytes'])

if __name__=='__main__':generate()
