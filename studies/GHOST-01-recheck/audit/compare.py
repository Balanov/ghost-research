"""Independent audit: only the Python standard library; no imports from GHOST-01."""
import csv, json, re, hashlib
from pathlib import Path
from collections import defaultdict
from statistics import median

ROOT=Path(__file__).resolve().parent
P=ROOT.parent/'clean'/'ghost-transfer'
MEAS=('scan','eager','defer')


def load(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def check(value,msg):
    if not value: raise ValueError(msg)


def save(name,records):
    with (ROOT/name).open('w',encoding='utf-8',newline='') as out:
        w=csv.DictWriter(out,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader();w.writerows(records)


def percentile(values,q):
    s=sorted(values); i=q*(len(s)-1); lo=int(i)
    return s[lo] + (i-lo)*(s[min(lo+1,len(s)-1)]-s[lo])


def paired(a,b):
    return median(x/y for x,y in zip(a,b,strict=True))


def extract(folder):
    cases={}
    for fname,rounds,groups in [('raw.csv',15,32),('swap.csv',31,2)]:
        rows=load(folder/fname)
        check(len(rows)==rounds*groups*3,'Unexpected count')
        inputs=defaultdict(dict)
        for r in rows:
            case=r.get('case') or (r['package']+'/'+r['regime'])
            obs=(r['method'],int(r['round']))
            check(obs not in inputs[case],'Repeated observation')
            check(int(r['total_ns'])>0 and int(r['loops'])>0,'Nonpositive time or loops')
            inputs[case][obs]=r
        check(len(inputs)==groups,'Incomplete tasks')
        for case,batch in inputs.items():
            t={}; stats={}
            for m in MEAS:
                cells=[batch[m,i] for i in range(1,rounds+1)]
                tt=[int(r['total_ns'])/int(r['loops'])/1000 for r in cells]
                peaks={int(r['peak_bytes']) for r in cells};check(len(peaks)==1,'Inconsistent peak')
                t[m]=tt
                stats[m]=dict(q1=percentile(tt,.25),med=median(tt),q3=percentile(tt,.75),peak=peaks.pop())
            stats.update(ratio=paired(t['eager'],t['scan']),speed=paired(t['scan'],t['eager']),
                         ds=paired(t['defer'],t['scan']),de=paired(t['defer'],t['eager']),
                         peak_ratio=stats['eager']['peak']/stats['scan']['peak'],rows=int(cells[0].get('rows',1024)),
                         probes=int(cells[0].get('probes',128)))
            cases[case]=stats
    for row in load(folder/'summary.csv'):
        case=cases[row['package']+'/'+row['regime']]
        for key, field in [('ratio','eager_over_scan'),('ds','defer_over_scan'),('de','defer_over_eager')]:
            check(abs(case[key]-float(row[field]))<5.01e-10,'Summary ratio error')
        for m in MEAS:
            for tag,suffix in [('q1','_q1_us'),('med','_us'),('q3','_q3_us'),('peak','_bytes')]:
                check(abs(case[m][tag]-float(row[m+suffix]))<5.01e-7,'Summary timing error')
    return cases


def compare():
    md=(P/'paper/manuscript.md').read_text('utf-8')
    old=extract(P/'results');new=extract(P/'rerun')
    diffs=[];side=[];facts=[]
    def entry(table,case,metric,text,x,y):
        clean=text.replace(',','');digits=len(clean.split('.')[1]) if '.' in clean else 0
        same=abs(float(clean)-x)<=0.5000001*10**(-digits)
        diffs.append(dict(source=table,case=case,measure=metric,printed=clean,archived=round(x,9),
            fresh=round(y,9),change_pct=round((y/x-1)*100,4) if x else '',archive_rounds_to_printed=same))
    panel=[]
    for line in md.splitlines():
        if not line.startswith('|'):continue
        f=line.strip('|').split('|');key=f[0].lower()
        if key in ('near','far'):
            for m,t in zip(MEAS,f[1:4],strict=True):
                numbers=re.findall(r'[0-9]+[.][0-9]+',t.replace(',',''))
                for metric,n in zip(('med','q1','q3'),numbers,strict=True):
                    entry('Table 1',key,m+'_'+metric+'_us',n,old[key][m][metric],new[key][m][metric])
            entry('Table 1',key,'eager_over_scan',f[4],old[key]['ratio'],new[key]['ratio'])
        if key+'/all' in old:
            panel.append(key)
            for txt,(regime,metric) in zip(f[1:],[('all','rows'),('all','probes'),('all','ratio'),('repeat','ratio'),('single','ratio'),('all','peak_ratio')],strict=True):
                k=key+'/'+regime
                entry('Table 2',key,regime+'_'+metric,txt,old[k][metric],new[k][metric])
    check(len(panel)==10 and len(diffs)==80,'Table parsing changed')
    for src in [old,new]:
        all_=[src[k+'/all'] for k in panel]; singles=[src[k+'/single'] for k in panel]; repeats=[src[k+'/repeat'] for k in panel]
        val=dict(near=src['near']['ratio'],far=src['far']['speed'],first=src['control/first']['ratio'],last=src['control/last']['ratio'],
                 minpeak=min(x['peak_ratio'] for x in all_),maxpeak=max(x['peak_ratio'] for x in all_),
                 near_scan_bytes=src['near']['scan']['peak'],near_eager_bytes=src['near']['eager']['peak'],
                 far_scan_bytes=src['far']['scan']['peak'],far_eager_bytes=src['far']['eager']['peak'],
                 defer_full_pass=sum(x['ds']<=.8 for x in all_),defer_full_slower_vs_scan=sum(x['ds']>1 for x in all_),
                 defer_full_slower_vs_eager=sum(x['de']>1 for x in all_),defer_other_losses=sum(x['ds']>1 for x in singles+repeats))
        for title,group in [('all',all_),('single',singles),('repeat',repeats)]:
            val[title]=median(v['ratio'] for v in group)
            val[title+'_pass']=sum(v['ratio']<=.8 for v in group)
            val[title+'_slower']=sum(v['ratio']>1 for v in group)
        facts.append(val)
    printed={'near':'5.86','far':'34.78','first':'7.462','last':'0.02636','minpeak':'2.36','maxpeak':'5.19',
             'near_scan_bytes':'1,176','near_eager_bytes':'39,192','far_scan_bytes':'1,176','far_eager_bytes':'39,192',
             'all':'0.093','single':'32.883','repeat':'1.234'}
    for m,num in printed.items():
        check(num in md,m+' missing in text');entry('Text','aggregate',m,num,facts[0][m],facts[1][m])
    for k,v in {'all_pass':10,'single_pass':0,'repeat_pass':0,'repeat_slower':9,'single_slower':10,'defer_full_pass':8,'defer_full_slower_vs_eager':10,'defer_other_losses':20}.items():
        entry('Text','counts',k,str(v),facts[0][k],facts[1][k])
    for case in sorted(old):
        for m in MEAS:
            x=old[case][m];y=new[case][m]
            side.append(dict(case=case,method=m,archive_us=x['med'],rerun_us=y['med'],change_pct=(y['med']/x['med']-1)*100,
                     archive_q1=x['q1'],archive_q3=x['q3'],rerun_q1=y['q1'],rerun_q3=y['q3'],archive_peak=x['peak'],rerun_peak=y['peak']))
    failures=[r for r in diffs if not r['archive_rounds_to_printed']]
    obj=dict(facts=facts,archive=old,rerun=new,checks=len(diffs),mismatches=failures,
             peak_changes=sum(r['archive_peak']!=r['rerun_peak'] for r in side),
             arm_changes=[k for k in old if (old[k]['ds']>1)!=(new[k]['ds']>1)],
             threshold_changes=[k for k in old if (old[k]['ratio']<=.8)!=(new[k]['ratio']<=.8)])
    save('paper-vs-rerun.csv',diffs);save('all-timings.csv',side)
    (ROOT/'audit.json').write_text(json.dumps(obj,indent=2),encoding='utf-8')
    print('Numeric checks',len(diffs),'Mismatches',failures)
    print('Peak changes',obj['peak_changes'],'Threshold changes',obj['threshold_changes'],'defer vs scan flips',obj['arm_changes'])
    for f in facts:print(f)
    for m in ('all_ratio','repeat_ratio','single_ratio'):
        print(m,'largest relative change:',max((r for r in diffs if r['measure']==m),key=lambda r:abs(r['change_pct'])))
    check(not failures,'Review failed comparisons')

if __name__=='__main__':compare()
