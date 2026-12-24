"""Build the standalone bilingual GitHub Pages entry, entirely offline."""
from pathlib import Path
import base64, hashlib, io, json, re, sys, zipfile

ROOT=Path(__file__).resolve().parent
DOC=ROOT/'docs'
SRC=ROOT/'src'
STUDY=ROOT/'studies/GHOST-04'
sys.path[:0]=[str(ROOT),str(STUDY),str(SRC)]
from audit import audit, need, sha
from languages import LANGUAGES
import reproduce


def text(p):return p.read_text('utf8')


def esc(s):
    return s.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;')


def bi(ru,en):
    return '<span lang="ru" class="ru">'+ru+'</span><span lang="en" class="en">'+en+'</span>'


def langbar():
    out=['<div class="langbar" role="tablist" aria-label="'+esc('Язык / Language')+'">']
    for i,L in enumerate(LANGUAGES):
        out.append('<button role="tab" id="tab-%s" data-lang="%s" aria-selected="%s" aria-controls="panel-%s" tabindex="%d" style="--c:%s;--n:%s;--d:%s"><i></i>%s</button>'
                   % (L['code'],L['code'],'true' if i==0 else 'false',L['code'],0 if i==0 else -1,L['light'],L['night'],L['dark'],esc(L['name'])))
    out.append('</div><div class="langprogress" aria-hidden="true"><i></i></div>')
    return ''.join(out)


def headline():
    def ems(tpl):
        return ''.join('<em data-for="%s"%s>%s</em>' % (L['code'],' class="on"' if i==0 else '',tpl % esc(L['name']))
                       for i,L in enumerate(LANGUAGES))
    return ('<h1><span class="ru">Что можно ускорить<br><span class="h1line">%s</span></span>'
            '<span class="en">Find ways to speed up<br><span class="h1line">%s</span></span></h1>'
            % (ems('в %s-коде?'),ems('your %s code')))


def ledes():
    out=['<div class="ledes">']
    for i,L in enumerate(LANGUAGES):
        out.append('<p class="lede" data-for="%s"%s>%s</p>' % (L['code'],' class="on"' if i==0 else '',bi(*L['lede'])))
    out.append('</div>')
    return ''.join(out)


GHOST_SVG=('<svg class="heroGhost" role="img" aria-label="GHOST" viewBox="0 0 150 135">'
           '<path d="M9 45h14M16 38v14m107 51h16m-8-8v16M116 16h10m-5-5v10" stroke="var(--lang-dark)" stroke-width="3.2" stroke-linecap="round"/>'
           '<ellipse cx="77" cy="122" rx="39" ry="5" fill="#091627"/>'
           '<g transform="rotate(-10 77 69)"><use x="15" y="4" width="117" height="118" href="#mascot"/></g></svg>')


def panel(L):
    code=L['code']
    lines=''.join('<div class="example-line"><span>%s</span><code>%s</code></div>' % (bi(a,b),esc(c)) for a,b,c in L['lines'])
    return ('<article class="bench" id="panel-%s" role="tabpanel" aria-labelledby="tab-%s" data-for="%s" aria-label="%s">'
            '<div class="terminalhead"><span class="filemark">%s</span> %s <span>/</span> <b>%s</b></div>'
            '<div class="sample"><div class="caseheading">%s</div><div class="langsig"><code>%s</code></div>%s</div>'
            '<p class="case-intro">%s</p>'
            '<div class="preview">%s<div class="patch-key">%s</div></div>'
            '<div class="verified"><div class="meterhead"><strong>✓</strong><span>%s <b>%s</b></span></div>'
            '<ul class="vlist"><li><b>%d</b><span>%s</span></li><li><span>%s</span></li></ul></div>'
            '<div class="terminalfoot"><span>%s</span><a href="https://github.com/Balanov/ghost-research/blob/main/%s">%s ↗</a></div>'
            '</article>') % (code,code,code,esc(L['name']),
                             bi('Пример','Example'),esc(L['name']),esc(L['head']),
                             bi(*L['heading']),esc(L['sig']),GHOST_SVG,
                             bi(*L['intro']),
                             lines,bi(*L['key']),
                             bi(*L['check']),esc(L['tool']),
                             L['cases'],bi('примеров в тестах пакета: что находит и что оставляет','fixtures in the pack’s tests: what it finds and what it leaves alone'),
                             bi('Замеров скорости нет: это гипотеза для вашей нагрузки.','No timings: this is a hypothesis for your workload.'),
                             bi('Статус needs_workload · без замеров','Status needs_workload · no timings'),
                             L['test'],bi('Тесты пакета','Pack tests'))


def panels():
    return ''.join(panel(L) for L in LANGUAGES if 'lines' in L)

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
    sources.extend(sorted((ROOT/'ghostscan').rglob('*.py')))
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

По умолчанию сканируются все языки; --lang оставляет один. / All languages are scanned by default; --lang keeps one.
`python -I -B ghost.py langs` — список / list.
`python -I -B ghost.py scan ../my-project ../ghost-report --lang go`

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
           'JS':text(SRC/'exhibits.js')+chr(10)+text(SRC/'slider.js')+chr(10)+text(SRC/'actions.js'),
           'LANGBAR':langbar(),'H1':headline(),'LEDES':ledes(),'PANELS':panels(),
           'DESC':', '.join(L['name'] for L in LANGUAGES)}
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
