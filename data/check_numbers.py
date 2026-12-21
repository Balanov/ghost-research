"""Read-only cross-check of the small chart data package. Python >=3.10."""
from pathlib import Path
import csv,statistics,hashlib
R=Path(__file__).resolve().parent

def data(filename):
    with (R/filename).open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))

def check(ok,n):
    if not ok:raise ValueError('Failed: '+str(n))

def ratio(rows,x,y):return statistics.median(float(r[x])/float(r[y]) for r in rows)

for line in (R/'SHA256SUMS').read_text('utf8').splitlines():
    digest,name=line.split('  ',1);check(hashlib.sha256((R/name).read_bytes()).hexdigest()==digest,name)
rounds=data('inventory-ms.csv');check(len(rounds)==90,'round count')
counts=[]
for cycle in ('1','2'):
    for worker in ('1','2','3'):
        r=[v for v in rounds if v['batch']==cycle and v['worker']==worker]
        check(sorted(int(x['round']) for x in r)==list(range(1,16)),'15 unique pairs')
        counts.append(sum(float(x['grouped'])<float(x['cached']) for x in r))
        print('03',cycle,worker,'saved vs cache %',round(100*(1-ratio(r,'grouped','cached')),2))
check(counts==[13,15,13,13,15,14],'paired wins');print(sum(counts),'wins in',len(rounds))
fields=data('header-calls.csv');m=data('metadata-us.csv');check(len(fields)==20 and len(m)==900,'02 count')
counts=[sum(int(x[k]) for x in fields) for k in ('stock','cached')];check(counts==[618,68],'calls');print('02 calls',counts)
pass_sets=[]
for worker in ('1','2','3'):
    rr={}
    for item in fields:
        group=[x for x in m if x['worker']==worker and x['release']==item['release']]
        check(sorted(int(x['round']) for x in group)==list(range(1,16)),'02 pairing')
        rr[item['release']]=ratio(group,'cached','stock')
    check(len(rr)==20,'02 panel');pass_sets.append({n for n,v in rr.items() if v<=.8})
    print('02',worker,'median savings %',round(100*(1-statistics.median(rr.values())),2))
check(len(set.intersection(*pass_sets))==16,'stable wins')
swap=data('swap-us.csv');check(len(swap)==124,'swap count')
for batch in ('1','2'):
    for key in ('near','far'):
        r=[x for x in swap if x['layout']==key and x['batch']==batch]
        check(sorted(int(x['round']) for x in r)==list(range(1,32)),'01 pairing')
        print('01',batch,key,round(ratio(r,'eager','scan') if key=='near' else ratio(r,'scan','eager'),2))
refused=data('decisions.csv');check(len(refused)==48 and all(x['decision']=='abstain_support' and x['hits']=='0' and x['misses']=='172' for x in refused),'abstentions')
tests=[x for x in data('tests.csv') if x['module']=='all'];check(len(tests)==3 and all((x['passed'],x['skipped'],x['errors'],x['failures'])==('88','4','0','0') for x in tests),'tests')
print('OK: chart data, paired estimates and negative results. This is a recount, not a fresh benchmark.')
