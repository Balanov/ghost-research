"""Reconstruct the GHOST website from observations, with Python's stdlib only."""
from pathlib import Path
import argparse, csv, hashlib, io, json, statistics as st, zipfile
R=Path(__file__).resolve().parent
# The GitHub checkout has the code and compact CSV exports. The original
# observations live inside the checksum-pinned snapshot. No extraction needed.
SNAPSHOT=R/'docs/GHOST-Research.zip'
SNAPSHOT_SHA='ef4f8a6ee2be28bbbccb4d13de7de952d2df75240da96187ea5fd24e15ea89c7'
if hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()!=SNAPSHOT_SHA:
    raise ValueError('GHOST 01-03: unexpected snapshot')
ARCHIVE=zipfile.Path(SNAPSHOT)/'GHOST-Research'
S=ARCHIVE/'studies'
A=S/'GHOST-01-recheck'
B=S/'GHOST-02'
C=S/'GHOST-03'


def require(ok,why):
    if not ok:raise ValueError(why)


def records(path):
    with path.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))


def median(a):return st.median(list(a))


def ratio(pairs,a,b):return median(x[a]/x[b] for x in pairs)


def check_archive(n):
    file=io.BytesIO((ARCHIVE/'archives'/('GHOST-0'+str(n)+'.zip')).read_bytes())
    with zipfile.ZipFile(file) as z:
        require(z.testzip() is None,'CRC failure')
        for entry in z.namelist():
            file=S/entry
            require('..' not in entry.split('/') and file.read_bytes()==z.read(entry),entry)


def inventory(rows):
    observed={(x['batch'],x['worker'],x['round']) for x in rows}
    expected={(b,w,i) for b in (1,2) for w in (1,2,3) for i in range(1,16)}
    require(len(rows)==90 and observed==expected,'Missing or repeated inventory round')
    require(all(min(row[k] for k in ('stock','cached','grouped'))>0 for row in rows),'Invalid time')
    result=[]
    for b in (1,2):
        for w in (1,2,3):
            series=[x for x in rows if x['batch']==b and x['worker']==w]
            result.append(dict(batch=b,worker=w,wins=sum(x['grouped']<x['cached'] for x in series),
              saving=100*(1-ratio(series,'grouped','cached')),vs_stock=100*(1-ratio(series,'grouped','stock')),
              ms=[median(x[k] for x in series) for k in ('stock','cached','grouped')]))
    return result


def make_inventory():
    rows=[];refs=[];fingerprints=set()
    for batch,base in enumerate([C,C/'recheck'],1):
        refs.extend(records(base/'comparison.csv'))
        for worker in (1,2,3):
            folder=base/'inventory'/('run'+str(worker));times={}
            for x in records(folder/'timings.csv'):
                if x['case']!='ALL':continue
                key=int(x['block']),x['arm'];require(key not in times and int(x['loops'])==1,'Unexpected inventory sample')
                times[key]=int(x['ns'])/1e6
            require(len(times)==45,'Wrong arm count')
            for k in range(1,16):
                rows.append(dict(batch=batch,worker=worker,round=k,**{a:times[k,a] for a in ('stock','cached','grouped')}))
            names=[r for r in records(folder/'outputs.csv') if r['case']=='ALL']
            require(len(names)==3,'Output receipts')
            fingerprints.update((r['sha256'],int(r['bytes'])) for r in names)
    require(len(fingerprints)==1,'JSON drift');stats=inventory(rows)
    for a,b in zip(stats,refs,strict=True):
        for k,t in [('saving','saved_vs_cache'),('vs_stock','saved_vs_stock')]:
            require(abs(a[k]-float(b[t]))<1e-6,'Different paired statistic')
        require(int(b['faster_than_cache'])==a['wins'],'Different outcome')
    return rows,stats,next(iter(fingerprints))


def make_swap():
    results=[];table=[]
    for idx,folder in enumerate(('results','rerun'),1):
        raw=records(A/'clean/ghost-transfer'/folder/'swap.csv');times={}
        for x in raw:
            key=x['case'],int(x['round']),x['method'];require(key not in times,'Duplicate swap datum')
            times[key]=int(x['total_ns'])/int(x['loops'])/1000
        require(len(times)==186,'Incomplete swap')
        out={}
        for layout in ('near','far'):
            pairs=[dict(batch=idx,layout=layout,round=k,**{a:times[layout,k,a] for a in ('scan','eager','defer')}) for k in range(1,32)]
            table+=pairs
            out[layout]=dict(ratio=ratio(pairs,'eager','scan') if layout=='near' else ratio(pairs,'scan','eager'),
                             medians=[median(p[m] for p in pairs) for m in ('scan','eager','defer')])
        results.append(out)
    return results,table


def make_cache():
    out=[];raw=[];counts=None;packages=None
    for i in (1,2,3):
        base=B/'reproduction/extension'/('run'+str(i))
        inputs={r['case']:(int(r['get_all_stock']),int(r['get_all_cached'])) for r in records(base/'inputs.csv') if r['panel']=='new'}
        if packages is None:packages=inputs
        require(len(inputs)==20 and packages==inputs,'Panel drift')
        counts=[sum(v[j] for v in inputs.values()) for j in (0,1)]
        printed=next(r for r in records(B/'summary.csv') if r['test']=='previous-pipeline-vs-stdlib' and r['panel']=='new' and int(r['process'])==i)
        block={}
        for row in records(base/'observations.csv'):
            if row['panel']!='new' or row['scope']!='pipeline' or row['variant'] not in ('stdlib','cached'):continue
            k=row['case'],int(row['round']),row['variant'];require(k not in block,'Duplicate cache row')
            block[k]=int(row['elapsed_ns'])/int(row['loops'])/1000
        require(len(block)==600,'Cache trial count')
        per=[]
        for name,(calls,kept) in sorted(inputs.items()):
            pairs=[dict(worker=i,release=name,round=k,stock=block[name,k,'stdlib'],cached=block[name,k,'cached']) for k in range(1,16)]
            raw+=pairs
            per.append(dict(name=name,calls=calls,kept=kept,ratio=ratio(pairs,'cached','stock'),
                       stock=median(r['stock'] for r in pairs),cached=median(r['cached'] for r in pairs)))
        value=100*(1-median(t['ratio'] for t in per));wins=sum(t['ratio']<=.8 for t in per)
        require(abs(value-float(printed['time_saved_pct']))<1e-6 and wins==int(printed['win20']),'Different cache estimate')
        out.append({'saving':value,'pass':wins,'per':per})
    return out,counts,raw,[dict(release=k,stock=v[0],cached=v[1]) for k,v in sorted(packages.items())]


def derive():
    rounds,group,fingerprint=make_inventory();swap,swaps=make_swap();cache,calls,measure,fields=make_cache()
    decisions=records(C/'release-decisions.csv');matrix=records(C/'cpython/three-way/matrix.csv')
    require(len(decisions)==48 and len({r['id'] for r in decisions})==48,'Bad decision table')
    automatic=[len(decisions),sum(int(t['hits']) for t in decisions),sum(int(t['misses'])+int(t['hits']) for t in decisions),sum(t['decision']!='abstain_support' for t in decisions)]
    require(all((int(t['passed']),int(t['skipped']),int(t['errors']),int(t['failures']))==(88,4,0,0) for t in matrix if t['module']=='all') and len(matrix)==12,'Upstream tests')
    data=dict(rounds=rounds,group=group,wins=sum(g['wins'] for g in group),hash=fingerprint,swap=swap,swaps=swaps,cache=cache,calls=calls,measure=measure,fields=fields,automatic=automatic,decisions=decisions,matrix=matrix)
    require(data['wins']==83 and calls==[618,68] and automatic==[48,0,8256,0],'Unexpected headline')
    return data


def tables(data):
    for key,fn in [('rounds','inventory-ms'),('swaps','swap-us'),('measure','metadata-us'),('fields','header-calls'),('decisions','decisions'),('matrix','tests')]:
        rows=data[key];stream=io.StringIO();w=csv.DictWriter(stream,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        yield fn+'.csv',stream.getvalue().encode()


def main():
    a=argparse.ArgumentParser();a.add_argument('--export',action='store_true');args=a.parse_args()
    for i in (1,2,3):check_archive(i)
    data=derive()
    for file,blob in tables(data):
        dst=R/'data'/file
        if args.export:dst.write_bytes(blob)
        else:require(dst.read_bytes()==blob,'Different chart CSV: '+file)
    print('01',[(round(r['near']['ratio'],2),round(r['far']['ratio'],2)) for r in data['swap']])
    print('02',data['calls'],[round(t['saving'],2) for t in data['cache']])
    print('03',data['wins'],'of',len(data['rounds']),[round(x['saving'],2) for x in data['group']])
    print('Automatic: sites, hits, queries, supported',data['automatic'])

if __name__=='__main__':main()
