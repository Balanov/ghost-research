import sys, pathlib, unittest, random
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))

class Followup(unittest.TestCase):
    def setUp(self):
        import candidates as c
        self.c=c

    def test_first_object_and_negative_lookups(self):
        a=('a',3); b=('a',4)
        found=self.c.memo([a,b],['x','a','x','a'])
        self.assertEqual(found,[None,a,None,a]);self.assertIs(found[-1],a)
        self.assertIs(self.c.memo([b,a],['a'])[0],b)

    def test_inputs_against_reference(self):
        rng=random.Random(2103)
        for _ in range(1000):
            rows=[(rng.choice(['A','a','','B','ё']),i) for i in range(rng.randrange(25))]
            keys=rng.choices(['A','a','','B','ё','miss'],k=rng.randrange(60))
            self.c.check(rows,keys,self.c.memo(rows,keys))

    def test_order_duplicates_and_normalization(self):
        msg=self.c.parse(b'Name: foo\nKeywords: foo bar\nClassifier: a\nName: later\nclassifier: b\nClassifier: c\nX-Z: x\nX_Z: y\nX-Z: z\n\nbody')
        for fn in self.c.CONVERT.values():
            obj=fn(msg)
            self.assertEqual(obj['name'],'foo')
            self.assertEqual(obj['classifier'],['a','b','c'])
            self.assertEqual(obj['keywords'],['foo','bar'])
            self.assertEqual(obj['x_z'],'x')
            self.assertEqual(self.c.wire(obj),self.c.wire(msg.json))
            self.assertEqual(list(obj),list(msg.json))

    def test_no_stale_result_or_missing_key(self):
        msg=self.c.parse(b'Name: a\nClassifier: b\n')
        self.assertEqual(self.c.cached(msg)['classifier'],['b'])
        msg['Classifier']='c'
        self.assertEqual(self.c.cached(msg)['classifier'],['b','c'])
        self.assertEqual(self.c.cached(self.c.parse(b'')),{})

    def test_random_metadata_wire(self):
        rng=random.Random(643)
        names=['Name','Keywords','KEYWORDS','Classifier','Classifier','classifier','Requires-Dist','X-Field','X_Field','Version']
        for _ in range(300):
            source=''.join(f'{rng.choice(names)}: p {j}\n' for j in range(rng.randrange(1,21)))+'\nnotes'
            raw=source.encode()
            for fn in [self.c.uncached,self.c.cached]:
                self.assertEqual(self.c.convert(raw,fn),self.c.convert(raw,self.c.stock))

    def test_calls_are_measured_not_estimated(self):
        raw=b'Name: t\n'+b'Requires-Dist: abc\n'*7
        self.assertEqual(self.c.count_get_all(raw,self.c.stock),7)
        self.assertEqual(self.c.count_get_all(raw,self.c.cached),1)

if __name__=='__main__':unittest.main(verbosity=2)
