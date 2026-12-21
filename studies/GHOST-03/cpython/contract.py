"""Contract tests for the optional single-pass challenger, never for earlier A/B counts."""
import sys,unittest,email,importlib.util,random,itertools,json,hashlib
from pathlib import Path
from importlib.metadata import _adapters as stock

CANDIDATE=stock

def parse(m,s):return m.Message(email.message_from_string(s))
def ordered(value):return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()

class Semantics(unittest.TestCase):
    def test_no_group_rescan(self):
        m=parse(CANDIDATE,'Name: Demo\n'+'Classifier: a\n'*7);calls=[];original=m.get_all
        def count(*a):calls.append(a[0]);return original(*a)
        m.get_all=count
        self.assertEqual(m.json,{'name':'Demo','classifier':['a']*7})
        self.assertEqual(len(calls),0)

    def test_normalized_collisions(self):
        for fields in itertools.permutations(['X-Y: a','X_Y: b','X-Y: c','Classifier: z','classifier: d']):
            doc='\n'.join(fields)+'\n'
            self.assertEqual(ordered(parse(stock,doc).json),ordered(parse(CANDIDATE,doc).json))

    def test_multiple_values_interleaved(self):
        s='Name: First\nPROJECT-URL: A\nName: Second\nproject-url: B\nKeywords: a  b\n\nnotes'
        self.assertEqual(parse(CANDIDATE,s).json,{'name':'First','project_url':['A','B'],'keywords':['a','b'],'description':'notes'})

    def test_no_persistent_cache(self):
        m=parse(CANDIDATE,'Classifier: a\n');a=m.json;a['classifier'].append('not real');m['Classifier']='b'
        self.assertEqual(m.json['classifier'],['a','b'])

    def test_fallback_subclass(self):
        class Custom(CANDIDATE.Message):
            def get_all(self,key):return ['custom']
        m=Custom(email.message_from_string('Classifier: a\n'))
        self.assertEqual(m.json['classifier'],['custom'])

    def test_generated(self):
        rng=random.Random(901);labels=['Classifier','project-url','Project_URL','Project-URL','Version','Name','X-Y','X_Y','KEYWORDS','Keywords','Requires-Dist','Provides-Extra','license']
        for _ in range(1200):
            text=''.join(f'{rng.choice(labels)}: {rng.choice(["", "A  B", "café", "пример", "ok"])} {i}\n' for i in range(rng.randrange(32)))
            self.assertEqual(ordered(parse(CANDIDATE,text).json),ordered(parse(stock,text).json))

if __name__=='__main__':
    import subprocess
    if len(sys.argv)!=2:raise SystemExit('contract.py PATH_TO_PYTHON_3_15_3_TAR_XZ')
    raise SystemExit(subprocess.call([sys.executable,'-I','-B',str(Path(__file__).with_name('challenger.py')),sys.argv[1]]))
