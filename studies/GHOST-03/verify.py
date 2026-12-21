"""Offline audit, no source archive, inputs or network needed."""
from pathlib import Path
import sys,csv,json,statistics as st,math,hashlib,collections,subprocess,argparse
ROOT=Path(__file__).resolve().parent
DATA=ROOT
sys.path.insert(0,str(ROOT))
from corpus import load,sha
from explore import conclude
ARMS=['stock','cached','grouped']

def check(b,s):
    if not b:raise ValueError(s)

def read(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))

def emit(p,items):
    with p.open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,list(items[0]),lineterminator='\n');writer.writeheader();writer.writerows(items)

def audit_matrix():
    data=[];coverage=[]
    batches=[('observed',['stock','patched']),('three-way',['stock','patched','grouped'])]
    if DATA!=ROOT:batches=batches[1:]
    for matrix,vs in batches:
        folder=ROOT/'cpython'/matrix if DATA==ROOT else DATA/'matrix'
        info=load(folder/'receipt.json')
        check(info['cleanup'] and info['all_outcomes_equal'] and info['version']=='3.15.3',matrix)
        check(info['diff_sha256']==sha((ROOT/'cpython/GHOST-02.diff').read_bytes()),'Patch changed')
        if matrix=='three-way':check(info['grouped_sha256']==sha((ROOT/'cpython/GHOST-03.diff').read_bytes()),'Challenger changed')
        entries=read(folder/'matrix.csv');base=load(folder/'stock-all.json')['methods']
        seen=set()
        for row in entries:
            run=row['variant'];case=row['module'];key=run+'-'+case
            check(run in vs and key not in seen,key);seen.add(key)
            outcome=load(folder/(key+'.json'));methods=outcome['methods']
            expected={k:v for k,v in base.items() if case=='all' or '.'+case+'.' in k}
            check(methods==expected and len(methods)==int(row['total']),key+' mismatch')
            check(outcome['ok'] and outcome['exit_code']==0 and outcome['after_exit']['available'],key+' failed')
            check(outcome['canary_calls']=={'stock':3,'patched':1,'grouped':0}[run],key+' variant')
            coverage=[n for n,e in base.items() if e['json_calls']]
            check(sum(t['outcome']=='pass' for t in methods.values())==int(row['passed']),key)
            check(sum(t['outcome']=='skip' for t in methods.values())==int(row['skipped']),key)
            after=outcome['after_gc'];held=not after['rename']['available']
            if held:check(after['rename']['winerror']==32 and any(o['same_file'] and o['open'] for o in after['fastpath_owners']),key+' lock')
            data.append(dict(batch=matrix,variant=run,module=case,passed=int(row['passed']),skipped=int(row['skipped']),
                  direct_tests=sum(t['json_calls']>0 for t in methods.values()),before=outcome['before']['rename']['available'],
                  lock_after_gc=held,released_on_exit=outcome['after_exit']['available']))
        check(len(seen)==4*len(vs),matrix)
        for v in vs:
            r=load(folder/(v+'-isolate.json'));g=r['after_gc'];x=r['after_invalidation_and_gc']
            check(not g['in_sys_path'] and g['rename']['winerror']==32 and g['open_zip_objects']==1 and g['fastpath_owners'][0]['same_file'],v)
            check(x['rename']['available'] and x['lru_entries']==0 and x['open_zip_objects']==0,v+' clear')
    print('Direct JSON tests:',coverage);return data


def stats():
    releases=load(ROOT/'panel.lock.json')['releases'];n=len(releases)
    check(n==100 and set(releases)==set(load(ROOT/'projects.txt').split()),'Cohort changed')
    cases=set(releases)|{'ALL','one'}; fingerprints={};summary=[];detail=[];bundle=[]
    for i in (1,2,3):
        dr=DATA/'inventory'/('run'+str(i));meta=load(dr/'runtime.json');peaks=meta['inventory_peak']
        check(meta['version']=='3.15.3' and meta['seed']==90300+i and meta['documents']==n,'Environment changed')
        rows=read(dr/'outputs.csv');check(len(rows)==306,'hash row count')
        check({(r['case'],r['arm']) for r in rows}=={(name,arm) for name in cases for arm in ARMS},'hash coverage')
        for r in rows:
            k=r['case'];v=r['sha256'],int(r['bytes']);check(fingerprints.setdefault(k,v)==v,k+' parity')
        arr=read(dr/'timings.csv');check(len(arr)==3378,'timing count')
        series=collections.defaultdict(dict);positions=collections.defaultdict(list)
        for r in arr:
            key=r['case'],int(r['block']);a=r['arm'];positions[key].append(int(r['position']))
            check(a not in series[key] and int(r['loops'])>0 and int(r['ns'])>0,'invalid block')
            series[key][a]=int(r['ns'])/int(r['loops'])/1e6
        for k in sorted(cases):
            count=15 if k=='ALL' else 11
            check(all(sorted(positions[k,j])==[1,2,3] for j in range(1,count+1)),k)
            a=[series[k,j] for j in range(1,count+1)]
            ratio=lambda x,y:[row[x]/row[y] for row in a]
            v=ratio('grouped','stock');w=ratio('grouped','cached');z=ratio('cached','stock')
            row=dict(process=i,case=k,blocks=count,**{f'{m}_ms':st.median(t[m] for t in a) for m in ARMS},
               saved_vs_stock=100*(1-st.median(v)),saved_vs_cache=100*(1-st.median(w)),cache_vs_stock=100*(1-st.median(z)),
               paired_ms_saved_vs_cache=st.median(r['cached']-r['grouped'] for r in a),faster_than_cache=sum(q<1 for q in w),
               q1_ratio_cache=st.quantiles(w,n=4,method='inclusive')[0],q3_ratio_cache=st.quantiles(w,n=4,method='inclusive')[2])
            if k=='ALL':
                summary.append(dict(row,peak_vs_cache=peaks['grouped']/peaks['cached'],**{f'{t}_peak':peaks[t] for t in ARMS}))
                bundle.extend(dict(process=i,block=j+1,**r) for j,r in enumerate(a))
            else:detail.append(row)
    print('Three inventory runs, paired reductions in percent:')
    for r in summary:print(r)
    docs=[r for r in detail if r['case']!='one'];events=[r for r in docs if r['saved_vs_cache']< -5]
    print('Per-document >5% losses:',[(r['process'],r['case'],round(r['saved_vs_cache'],1)) for r in events])
    print('One-field control vs stock:',[round(r['saved_vs_stock'],2) for r in detail if r['case']=='one'])
    gate=all(r['saved_vs_cache']>=10 and r['peak_vs_cache']<=1.25 for r in summary)
    print('Case count:',len(fingerprints),'inventory fingerprint:',fingerprints['ALL'],'gate',gate)
    return summary,detail,bundle,gate


def review_decision(timing,evidence):
    if any(int(evidence.get(k,0))<=0 for k in ('heldout_hits','heldout_misses','usable_direct_hints')):
        return 'abstain_support'
    return 'manual_review_only' if timing=='kernel_only' else 'abstain_timing'


def main(write):
    matrix=audit_matrix();summary,detail,bundle,gate=stats()
    root=DATA/'discovery';rows,report=conclude(root)
    check(report==load(root/'report.json'),'Search report drift')
    assert_csv=lambda rows,old:len(rows)==len(old) and all({k:('' if v is None else str(v)) for k,v in r.items()}==o for r,o in zip(rows,old))
    check(assert_csv(rows,read(root/'decisions.csv')),'Decision mismatch')
    fixtures=DATA/'fixture-evidence';f=load(fixtures/'summary.json');items=read(fixtures/'fixtures.csv')
    check(f['total']==len(items) and all(row['stock']==row['cached']==row['grouped'] for row in items),'Fixture disagreement')
    cover=read(fixtures/'coverage.csv');check(sum(int(r['heldout_hits']) for r in cover)==f['heldout_hits'],'hits')
    support={c['id']:c for c in cover}
    check(len(support)==len(rows) and set(support)=={r['id'] for r in rows},'Unmatched coverage')
    final=[dict(id=r['id'],project=r['project'],file=r['file'],line=r['line'],timing=r['verdict'],
                hits=support[r['id']]['heldout_hits'],misses=support[r['id']]['heldout_misses'],
                direct=support[r['id']]['usable_direct_hints'],decision=review_decision(r['verdict'],support[r['id']])) for r in rows]
    print('Final decisions',dict(collections.Counter(r['decision'] for r in final)))
    print('Input validity audit:',f)
    for fn,content in [('comparison.csv',summary),('document.csv',detail),('inventory-blocks.csv',bundle),('tests.csv',matrix),('release-decisions.csv',final)]:
        if write:emit(DATA/fn,content)
        else:check(assert_csv(content,read(DATA/fn)),fn+' drift')
    print('AUDIT OK. Inventory threshold met:',gate)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');p.add_argument('--fresh',type=Path)
    args=p.parse_args()
    if args.fresh:DATA=args.fresh.resolve()
    main(args.write)
