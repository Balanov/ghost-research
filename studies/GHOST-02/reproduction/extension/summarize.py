"""Summarize extension data independently of the reproduction code."""
import argparse,csv,json,statistics as s,collections
from pathlib import Path


def load(path):
    with path.open(encoding='utf8',newline='') as f: return list(csv.DictReader(f))


def summary(path):
    inputs={(r['panel'],r['case']):r for r in load(path/'inputs.csv')}
    obs=collections.defaultdict(dict)
    for r in load(path/'observations.csv'):
        key=(r['panel'],r['case'],r['scope'])
        token=(r['variant'],int(r['round']))
        if token in obs[key] or min(int(r[k]) for k in ('loops','elapsed_ns'))<=0:raise ValueError(key)
        obs[key][token]=r
    if len(obs)!=sum(1 if not v['output_sha256'] else 2 for v in inputs.values()):raise ValueError('incomplete input panel')
    rows=[]
    for (panel,case,scope),d in sorted(obs.items()):
        lookup=scope=='lookup'
        variants=['scan','eager','defer','memo'] if lookup else ['stdlib','uncached','cached']
        base=variants[0];candidate=variants[-1]
        if len(d)!=15*len(variants):raise ValueError('incomplete rounds')
        for rnd in range(1,16):
            if sorted(int(d[m,rnd]['position']) for m in variants)!=list(range(1,len(variants)+1)):raise ValueError('bad order')
        times={};peaks={};r=dict(panel=panel,case=case,scope=scope)
        for v in variants:
            group=[d[v,i] for i in range(1,16)]
            times[v]=[int(q['elapsed_ns'])/int(q['loops'])/1000 for q in group]
            pk={int(q['peak_bytes']) for q in group}
            if len(pk)!=1:raise ValueError('peak mismatch')
            peaks[v]=pk.pop()
            r[v+'_us']=s.median(times[v]);r[v+'_bytes']=peaks[v]
        def pair(v,w):return [a/b for a,b in zip(times[v],times[w],strict=True)]
        for v in variants[:-1]:r['vs_'+v]=s.median(pair(candidate,v))
        a=pair(candidate,base)
        r['q1'],r['ratio'],r['q3']=s.quantiles(a,n=4,method='inclusive')
        r['peak_ratio']=peaks[candidate]/peaks[base]
        r['best_median']=min(variants,key=lambda v:r[v+'_us'])
        r['faster_rounds']=sum(x<1 for x in a)
        r['stock_calls']=inputs[panel,case]['get_all_stock'];r['cached_calls']=inputs[panel,case]['get_all_cached']
        if lookup:r['eager_vs_scan']=s.median(pair('eager','scan'))
        rows.append(r)
    cols=list(dict.fromkeys(k for r in rows for k in r))
    with (path/'summary.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(rows)
    agg={}
    for tag in sorted({r['panel']+'/'+r['scope'] for r in rows}):
        group=[r for r in rows if r['panel']+'/'+r['scope']==tag]
        a=[r['ratio'] for r in group];summ=dict(n=len(a),median=s.median(a),win20=sum(x<=.8 for x in a),slower=sum(x>1 for x in a),slow5=sum(x>1.05 for x in a),
                peak=s.median(r['peak_ratio'] for r in group),max_peak=max(r['peak_ratio'] for r in group),best=dict(collections.Counter(r['best_median'] for r in group)))
        if 'vs_uncached' in group[0]:
            summ.update(uncached=s.median(r['vs_uncached'] for r in group),calls=[sum(int(r[t]) for r in group) for t in ['stock_calls','cached_calls']])
        agg[tag]=summ
        print(tag,summ)
    for r in rows:
        if r['panel']=='swap' or (r['panel']=='synthetic' and r['scope']=='pipeline'):
            print(r['case'], {k:round(v,5) if type(v)==float else v for k,v in r.items() if k.endswith('_us') or k.startswith('vs_') or k in ['best_median','peak_ratio','eager_vs_scan']})
    for r in sorted([x for x in rows if x['panel']=='new' and x['scope']=='pipeline'],key=lambda x:x['ratio']):
        print(r['case'], *[round(r[k],4) for k in ('stdlib_us','cached_us','ratio','peak_ratio')],r['stock_calls'],r['cached_calls'])
    (path/'report.json').write_text(json.dumps(dict(groups=agg,rows=rows),indent=2),encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path)
    summary(parser.parse_args().folder)
