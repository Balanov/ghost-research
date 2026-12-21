"""Build the standalone bilingual GitHub Pages entry, entirely offline."""
from pathlib import Path
import base64, hashlib, io, json, re, sys, zipfile

ROOT=Path(__file__).resolve().parent
DOC=ROOT/'docs'
SRC=ROOT/'src'
STUDY=ROOT/'studies/GHOST-04'
sys.path[:0]=[str(ROOT),str(STUDY)]
from audit import audit, need, sha
import reproduce


def text(p):return p.read_text('utf8')

def json_safe(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',chr(92)+'u003c')


def field_data():
    data={}
    for cycle in ('evidence','repeat'):
        folder=STUDY/cycle
        payload=audit(folder)
        payload['csv']=text(folder/'pairs.csv')
        payload['digest']=sha((folder/'pairs.csv').read_bytes())
        data[cycle]=payload
    need(data['evidence']['context']==data['repeat']['context'],'incompatible cycles')
    data['patches']={}
    for s in data['evidence']['scan']:
        name=s['unverified_preview']
        patch=text(STUDY/'evidence/scan'/name)
        need(patch==text(STUDY/'repeat/scan'/name),'changed patch')
        data['patches'][s['function']]=patch
    # Post-hoc call counts, not timing samples or a scanner capability.
    trace = json.loads(text(STUDY/'calls.json'))
    case = data['evidence']['context']['cases']['underscore']
    need(trace['names']==case['count'] and trace['output_sha']==case['sha'], 'different trace workload')
    need(trace['python']==data['evidence']['context']['python'], 'trace interpreter')
    for arm, lookups in [('base',2*trace['names']),('patch',0)]:
        need(trace[arm]=={'re.sub':lookups, 're._compile':lookups,
                           're._compiler.compile':0, 'Pattern.sub':2*trace['names']}, 'unexpected profile')
    need(trace['decorated_calls']=={'base': 2, 'patch': 2}, 'wrapper count changed')
    data['trace']=trace
    data['mit']=text(STUDY/'evidence/Inflection-LICENSE.txt')
    return data


def field_kit():
    buf=io.BytesIO();base=ROOT/'studies/GHOST-02'
    sources=[ROOT/'ghost.py',base/'ghost.py',base/'ghostlab/miner.py',base/'ghostlab/sources.py',base/'ghostlab/__init__.py']
    sources.extend(STUDY/name for name in ('protocol.json','audit.py','test_field.py','field.py','README.md','count_calls.py','calls.json'))
    for cycle in ('evidence','repeat'):
        folder=STUDY/cycle
        sources.append(folder/'integrity.json')
        sources.extend(folder/n for n in json.loads(text(folder/'integrity.json')))
    intro = """# GHOST · 04 / @Balanov

Откройте терминал в этой папке. Для поиска нужен Python 3.12+, без pip.
Замените ../my-project на путь к проекту, ../ghost-report — на новую папку вне проекта.
Сканер не запускает и не меняет ваш код. Откройте sites.json и проверьте *.unverified.diff.
Не делитесь отчётом без проверки: в нём есть фрагменты ваших исходников.
Одинакового ответа мало: убедитесь, что записи и сигналы сохранили число и порядок.

Open a terminal here. For a local scan use Python 3.12+; no pip install.
Replace ../my-project with the source directory and ../ghost-report with a new folder outside it.
Review sites.json and *.unverified.diff. The scanner does not run or edit your code.
Reports contain excerpts of your files; check before sharing them.
Matching output is not enough: preserve the count and order of writes and signals.

~~~sh
python -I -B ghost.py scan ../my-project ../ghost-report
~~~

Пересчитать два сохранённых цикла без сети / Recount both runs offline:

~~~sh
python -I -B ghost.py verify
~~~

[Опыт и команды / Case study and commands](studies/GHOST-04/README.md)

Demo downloads Inflection. Repeat downloads and runs pinned code; review field.py first.
Команда demo скачивает исходники. Repeat скачивает и запускает код: сначала изучите field.py.
AI assisted with code, experiments, analysis and writing. / В работе использовался ИИ.
"""
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
        def store(name, payload):
            info = zipfile.ZipInfo('GHOST-04/' + name, (2026,12,21,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, payload)
        store('README.md', intro.encode())
        for p in sorted(sources):
            need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(ROOT),'unexpected bundle path')
            store(p.relative_to(ROOT).as_posix(), p.read_bytes())
    raw=buf.getvalue()
    return dict(b64=base64.b64encode(raw).decode(),sha=sha(raw),size=len(raw))


def build():
    for i in (1,2,3):reproduce.check_archive(i)
    for key,blob in reproduce.tables(reproduce.derive()):
        need(blob==(ROOT/'data'/key).read_bytes(),'archive table '+key)
    previous=(reproduce.ARCHIVE/'index.html').read_text(encoding='utf8')
    fonts=previous.partition('<style>')[2].partition(':root {')[0]
    need(fonts.count('@font-face')==8,'archive fonts')
    field=field_data();kit=field_kit()
    slots={'FONTS':fonts,'CSS':text(SRC/'site.css'),'FIELD':json_safe(field),
           'KIT':json_safe(kit),'PAST':json_safe(previous),
           'JS':text(SRC/'exhibits.js')+chr(10)+text(SRC/'actions.js')}
    def translation(m):
        return '<span lang="ru" class="ru">'+m[1]+'</span><span lang="en" class="en">'+m[2]+'</span>'
    template=re.sub(r'\[\[([^|]+)\|([^\]]+)\]\]',translation,text(SRC/'index.in'))
    need('[[' not in template,'language placeholders')
    for key,value in slots.items():
        token='%%'+key+'%%';need(template.count(token)==1,'template slot '+key)
        template=template.replace(token,value)
    need('space.mcode.io' not in template and 'data-minimax-analytics' not in template,'invalid host')
    (DOC/'index.html').write_bytes(template.encode())
    public=['CITATIONS.bib','ghost-01.pdf','ghost-02.pdf','ghost-03.pdf','GHOST-Research.zip','index.html','THIRD_PARTY_NOTICES.txt']
    (DOC/'SHA256SUMS.txt').write_bytes(''.join(sha((DOC/n).read_bytes())+'  '+n+chr(10) for n in public).encode())
    print('Built',len(template.encode()),'bytes. Offline kit:',kit['size'],'bytes. Cases:',len(field['evidence']['report']))

if __name__=='__main__':build()
