"""Recompute reported evidence from raw timing pairs. No network or project imports."""
import sys,csv,json,hashlib,statistics as st,collections,subprocess,argparse,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ghostlab.learner import decide


def need(ok,label):
    if not ok:raise ValueError(label)


def load(path):return json.loads(path.read_text('utf8'))
def table(path):
    with path.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))

def save(path,rows):
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def close(x,y):need(math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10),(x,y))


def analyze():
    detail=[];overview=[]
    panel=load(ROOT/'sources.lock.json')['panel']
    def add(test,proc,group,runs,count):
        vals=[];a=[];b=[];peaks=[]
        expected=sorted(tag for tag in panel if panel[tag]['group']==group)
        need(len(expected)=={'original':20,'new':20,'external':12}[group],'panel size')
        for tag in expected:
            r=runs[tag]
            need(sorted(r)==list(range(1,count+1)),(test,tag,'bad paired rounds'))
            base,alt,p0,p1=zip(*r.values())
            need(all(v>0 for v in base+alt),'nonpositive')
            ratios=[y/x for x,y in zip(base,alt)];v=st.median(ratios);vals.append(v)
            a.append(st.median(base));b.append(st.median(alt))
            if p0[0] is not None:
                need(len(set(p0))==len(set(p1))==1,'peak data');peaks.append(p1[0]/p0[0])
            q=st.quantiles(ratios,n=4,method='inclusive')
            detail.append(dict(test=test,process=proc,panel=group,release=tag,rounds=count,base_us=a[-1],candidate_us=b[-1],
                  ratio=v,reduction_pct=(1-v)*100,q1=q[0],q3=q[-1],stock_peak_bytes=p0[0],patch_peak_bytes=p1[0]))
        stats=dict(test=test,process=proc,panel=group,releases=len(vals),time_saved_pct=(1-st.median(vals))*100,
                   median_delta_us=st.median(i-j for i,j in zip(a,b)),win20=sum(t<=.8 for t in vals),
                   win10=sum(t<=.9 for t in vals),slower=sum(t>1 for t in vals),slower5=sum(t>1.05 for t in vals),
                   peak_ratio=st.median(peaks) if peaks else '')
        overview.append(stats)
        return stats,vals,peaks
    baseline=ROOT/'reproduction/extension';first=None
    for n in (1,2,3):
        dr=baseline/f'run{n}';proto=load(dr/'protocol.json');need(proto['python']=='3.15.3','wrong runtime')
        for name,digest in proto['sha256'].items():need(hashlib.sha256((baseline/name).read_bytes()).hexdigest()==digest,name)
        inputs=table(dr/'inputs.csv');need(len(inputs)==119,'inputs lost')
        if first is None:first=inputs
        need(inputs==first,'output digest drift')
        subset=[r for r in inputs if r['panel']=='new']
        need([sum(int(r[k]) for r in subset) for k in ('get_all_stock','get_all_cached')]==[618,68],'calls changed')
        raw=table(dr/'observations.csv');need(len(raw)==8490,'observation count')
        per={}
        for r in raw:
            key=(r['scope'],r['case'],r['variant'],int(r['round']))
            need(key not in per,'duplicate datum');per[key]=(int(r['elapsed_ns'])/int(r['loops'])/1000,int(r['peak_bytes']))
        for scope in ('mapping','pipeline'):
            for control in ('stdlib','uncached'):
                for group in ('new','original'):
                    runs=collections.defaultdict(dict)
                    for t in (r['case'] for r in inputs if r['panel']==group):
                        for i in range(1,16):
                            a,x=per[scope,t,control,i];b,y=per[scope,t,'cached',i];runs[t][i]=(a,b,x,y)
                    stats,_,_=add('previous-'+scope+'-vs-'+control,n,group,runs,15)
                    summary=load(dr/'report.json')['groups'][group+'/'+scope]
                    close(1-stats['time_saved_pct']/100,summary['median' if control=='stdlib' else 'uncached'])
    def readpairs(path):
        grouped=collections.defaultdict(dict)
        for q in table(path):
            n=int(q['block']);tag=q['release'];need(n not in grouped[tag],'duplicate')
            grouped[tag][n]=(int(q['stock_ns'])/int(q['stock_loops'])/1000,int(q['patch_ns'])/int(q['patch_loops'])/1000,
                       int(q['stock_peak']) if 'stock_peak' in q else None,int(q['patch_peak']) if 'patch_peak' in q else None)
        return grouped
    report=load(ROOT/'evidence/report.json');scans=report['scans']
    for c in scans:
        sites=load(ROOT/'evidence/scan'/c['project']/'sites.json')
        need(len(sites)==c['sites'] and sum(len(s['variants']) for s in sites)==c['variants'],'scan mismatch')
        need(c['files']==c['parsed']+c['parse_errors'],'lost parse errors')
    print('files, parsed, sites, variants:',*[sum(c[k] for c in scans) for k in ['files','parsed','sites','variants']])
    for c in report['tasks']:
        name=c['project'];base=ROOT/'evidence'/name
        selection=load(base/'selection.json');need(selection['winner']==c['winner'],'selection drift')
        trace=table(base/'search.csv');need(all(panel[x['release']]['group']=='original' for x in trace),'holdout leak')
        for x in trace:close(float(x['ratio']),(int(x['patch_ns'])/int(x['patch_loops']))/(int(x['stock_ns'])/int(x['stock_loops'])))
        need(c['status']=='review_candidate' and (base/'review_candidate.diff').is_file(),name+' verdict changed')
        for n in (1,2,3):
            dr=base/f'run{n}';rs=readpairs(dr/'pairs.csv');need(len(rs)==32,'release count')
            need(table(dr/'outputs.csv')==table(base/'run1/outputs.csv'),'response hash changed')
            for group in ('new','external'):
                row,vals,peaks=add(name+':'+c['function'],n,group,rs,11)
                close(1-row['time_saved_pct']/100,c['runs'][n-1][group]['ratio']);need(not decide(list(zip(vals,peaks))),'unexpected rejection')
    it=ROOT/'integration'
    for mode in ('stock','patched'):
        t=load(it/mode/'unittest.json');need(t['ok'] and not t['failed'] and not t['errors'],'suite errors')
        print(mode,'tests:',t['tests'],'skipped:',len(t['skipped']))
    for n in (1,2,3):
        dr=it/f'disk{n}';rs=readpairs(dr/'disk.csv');need(len(rs)==52,'disk cases')
        need(table(dr/'outputs.csv')==table(it/'disk1/outputs.csv'),'disk parity')
        for group in ('original','new','external'):
            row,_,_=add('cpython:PathDistribution+JSON',n,group,rs,11)
            close(1-row['time_saved_pct']/100,load(dr/'disk.json')[group]['ratio'])
    for test in sorted({x['test'] for x in overview}):
        for g in ('original','new','external'):
            rows=[x for x in overview if x['panel']==g and x['test']==test]
            if not rows:continue
            series=collections.defaultdict(list)
            for x in detail:
                if x['test']==test and x['panel']==g:series[x['release']].append(x['ratio'])
            print(test,g,','.join(f"{x['time_saved_pct']:.2f}" for x in rows), 'stable20',sum(max(v)<=.8 for v in series.values()),'median delta us',round(rows[0]['median_delta_us'],3))
    return detail,overview

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');args=p.parse_args()
    for s in ['tests.py','test_auto.py','reproduction/extension/test_extension.py']:
        proc=subprocess.run([sys.executable,'-I','-B',str(ROOT/s)],capture_output=True)
        if proc.returncode:sys.stderr.buffer.write(proc.stderr);raise SystemExit(proc.returncode)
        print('OK:',s)
    detail,overview=analyze()
    for fname,rr in [('per-release.csv',detail),('summary.csv',overview)]:
        if args.write:save(ROOT/fname,rr)
        else:
            cached=table(ROOT/fname)
            need(len(rr)==len(cached) and all(all(('' if v is None else str(v))==old[k] for k,v in fresh.items()) for fresh,old in zip(rr,cached)),fname+' mismatch')
    print('Evidence checked:',len(overview),'summaries,',len(detail),'release rows.')
