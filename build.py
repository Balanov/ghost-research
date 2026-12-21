"""Build the portable GHOST research page from audited local data. No network."""
import json,hashlib,base64,re,io,zipfile,sys,html
from pathlib import Path
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import reproduce as numbers
D=R/'data';src=R/'src'

def digest(blob):return hashlib.sha256(blob).hexdigest()
def b64(blob):return base64.b64encode(blob).decode('ascii')
def dump(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',chr(92)+'u003c')
def text(p):return p.read_text('utf8')

for n in (1,2,3):numbers.check_archive(n)
facts=numbers.derive()
for file,blob in numbers.tables(facts):
    if (D/file).read_bytes()!=blob:raise ValueError('Changed chart data: '+file)
for p in D.glob('*.csv'):
    lines=text(p).strip().splitlines();assert all('"' not in l and l.count(',')==lines[0].count(',') for l in lines),p
listed=sorted(list(D.glob('*.csv'))+[D/'check_numbers.py'])
(D/'SHA256SUMS').write_text(''.join(f'{digest(p.read_bytes())}  {p.name}\n' for p in listed),encoding='utf8',newline='\n')
with zipfile.ZipFile(R/'archives/GHOST-data.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for p in listed+[D/'SHA256SUMS']:
        info=zipfile.ZipInfo('GHOST-data/'+p.name,date_time=(2026,12,20,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
        z.writestr(info,p.read_bytes())
files={}
for f in list((R/'archives').glob('*.zip'))+list((R/'papers').glob('*.pdf'))+list((R/'papers').glob('*.bib'))+[R/'CITATIONS.bib']+list(D.glob('*.csv'))+[R/'studies/GHOST-03/cpython/GHOST-02.diff',R/'studies/GHOST-03/cpython/GHOST-03.diff']:
    buf=f.read_bytes();files[f.name]=dict(b64=b64(buf),size=len(buf),sha=digest(buf))
assert len(files)==19,len(files)
style=[]
for font in sorted((R/'assets').glob('*.woff2')):
    part,subset,weight,variant=font.stem.rsplit('-',3)
    family={'manrope':'Manrope','literata':'Literata','jetbrains-mono':'JetBrains Mono'}[part]
    glyphs='U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116' if subset=='cyrillic' else 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD'
    style.append('@font-face{font-family:"'+family+'";font-style:'+variant+';font-weight:200 800;font-display:swap;src:url(data:font/woff2;base64,'+b64(font.read_bytes())+') format("woff2");unicode-range:'+glyphs+'}')
license_text=text(R/'THIRD_PARTY_NOTICES.txt')
content=re.sub(r'\[\[([^|]+)\|([^\]]+)\]\]',lambda m:'<span class="ru">'+m[1]+'</span><span class="en">'+m[2]+'</span>',text(src/'index.in'))
if '[[' in content:raise ValueError('unresolved language tag')
content=content.replace('%%FONTS%%','\n'.join(style)).replace('%%CSS%%',text(src/'site.css'))
content=content.replace('%%FACTS%%',dump(facts)).replace('%%FILES%%',dump(files)).replace('%%JS%%',text(src/'exhibits.js')+'\n'+text(src/'actions.js'))
content=content.replace('%%TAIL_NOTICES%%',html.escape(license_text))
(R/'index.html').write_text(content,encoding='utf-8',newline='\n')
print('GHOST index.html',len(content.encode()),'bytes,',len(files),'embedded files,',len(style),'font subsets')
