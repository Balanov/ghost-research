"""Cross-check the delivered page and its attachments, not template wording."""
import base64,hashlib,io,json,unittest,zipfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DOC=ROOT/'docs'
FIELD=ROOT/'studies/GHOST-04'
sys.path.insert(0,str(FIELD))
from audit import audit,sha

def embedded(s,id):
    part=s.partition('<script id="'+id+'" type="application/json">')[2]
    if not part: raise AssertionError('missing embedded dataset '+id)
    return json.loads(part.partition('</script>')[0])

class Release(unittest.TestCase):
    def setUp(self):
        self.html=(DOC/'index.html').read_text('utf8')

    def test_receipts(self):
        data=embedded(self.html,'field')
        for k in ('evidence','repeat'):
            folder=FIELD/k
            self.assertEqual(data[k]['report'],audit(folder)['report'])
            self.assertEqual(data[k]['csv'].encode(),(folder/'pairs.csv').read_bytes())
        self.assertEqual(data['evidence']['context']['cases'],data['repeat']['context']['cases'])
        for entry in data['evidence']['scan']:
            self.assertEqual(data['patches'][entry['function']].encode(),(FIELD/'evidence/scan'/entry['unverified_preview']).read_bytes())

    def test_execution_counts_are_separate_from_timings(self):
        db = embedded(self.html,'field')
        self.assertIn('trace',db.keys())
        counts = json.loads((FIELD/'calls.json').read_bytes())
        self.assertEqual(db['trace'],counts)
        self.assertEqual(counts.get('decorated_calls'), {'base':2, 'patch':2})
        for key in ('evidence','repeat'):
            case=db[key]['context']['cases']['underscore']
            self.assertEqual(counts['output_sha'],case['sha'])
            self.assertEqual(counts['names'],case['count'])
        self.assertEqual([counts[v]['re._compile'] for v in ('base','patch')],[15330,0])
        for arm in ('base','patch'):
            self.assertEqual(counts[arm]['Pattern.sub'],15330)
            self.assertEqual(counts[arm]['re._compiler.compile'],0)

    def test_field_kit(self):
        kit=embedded(self.html,'kit'); raw=base64.b64decode(kit['b64'],validate=True)
        self.assertEqual(sha(raw),kit['sha'])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertIsNone(z.testzip())
            self.assertIn('GHOST-04/ghost.py',z.namelist())
            self.assertIn('GHOST-04/README.md',z.namelist())
            for n in z.namelist():
                self.assertNotIn('..',Path(n).parts)
                if n != 'GHOST-04/README.md':
                    self.assertEqual(z.read(n),(ROOT/n.removeprefix('GHOST-04/')).read_bytes())

    def test_unpacked_kit_does_not_require_a_checkout(self):
        import subprocess, tempfile
        raw=base64.b64decode(embedded(self.html,'kit')['b64'],validate=True)
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                z.extractall(tmp, members=[n for n in z.namelist() if n.startswith('GHOST-04/') and '..' not in Path(n).parts])
            cwd=Path(tmp)/'GHOST-04'
            example=Path(tmp)/'example'; example.mkdir()
            (example/'app.py').write_bytes(b'import re\ndef tidy(x): return re.sub("a+", "a", x)\n')
            (example/'app.js').write_bytes(b'function isValid(code) {\n  return new RegExp("^[A-Z]{3}$", "i").test(code);\n}\n')
            for args in [('verify',), ('scan','../example','../report'),('scan','../example','../report-js','--lang','javascript')]:
                result=subprocess.run([sys.executable,'-I','-B','ghost.py',*args],cwd=cwd,
                                      capture_output=True,timeout=35)
                self.assertEqual(result.returncode,0,result.stderr)
            both=json.loads((Path(tmp)/'report/summary.json').read_bytes())
            self.assertEqual(both['previews'],2)
            self.assertEqual(sorted(both['languages']),['javascript','python'])
            only=json.loads((Path(tmp)/'report-js/summary.json').read_bytes())
            self.assertEqual(only['previews'],1)
            self.assertEqual(sorted(only['languages']),['javascript'])
            self.assertEqual(json.loads((Path(tmp)/'report-js/sites.json').read_bytes())[0]['language'],'javascript')

    def test_prior_release_and_manifest(self):
        with zipfile.ZipFile(DOC/'GHOST-Research.zip') as z:
            original=z.read('GHOST-Research/index.html').decode()
        past=embedded(self.html,'past')
        self.assertEqual(original,past)
        files=embedded(past,'blobs');self.assertEqual(len(files),19)
        for name,rec in files.items():
            self.assertEqual(sha(base64.b64decode(rec['b64'])),rec['sha'],name)
        for row in (DOC/'SHA256SUMS.txt').read_text('utf8').splitlines():
            expected,n=row.split('  ');self.assertEqual(sha((DOC/n).read_bytes()),expected,n)
        self.assertNotIn('space.mcode.io',self.html)

if __name__=='__main__':unittest.main(verbosity=2)
