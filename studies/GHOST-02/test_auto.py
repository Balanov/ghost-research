import tempfile, pathlib, sys, unittest, re
root=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(root))

class Auto(unittest.TestCase):
    def test_automatic_no_target_name_or_import(self):
        from ghostlab.auto import recognize
        src="import re\nraise RuntimeError('module must never run')\ndef anonymize(raw):\n    return re.sub('[-_.]+','-',raw).lower()\n"
        cases=list(recognize(src))
        self.assertEqual(len(cases),1)
        self.assertEqual(cases[0]['site'].name,'anonymize')
        for kind in ['stock','pattern_all','bound_all']:
            self.assertEqual(cases[0]['funcs'][kind](['A__b','c','__']),('a-b','c','-'))

    def test_rejects_wildcards_side_effects_and_shadowing(self):
        from ghostlab.auto import recognize
        for f in ["re.sub(pattern,'-',arg)","re.sub('[.]+','-',other)","re.sub('[.]+','-',f(arg))","re.sub('(.+)+','',arg)","re.sub('[.]+', 'x',arg).pop()"]:
            self.assertEqual(list(recognize('import re\ndef clean(arg):return '+f+'\n')),[])
        for prefix in ['re=other\n','import something as re\n','@wrap\n']:
            self.assertFalse(list(recognize('import re\n'+prefix+"def clean(arg):return re.sub('[.]+','-',arg)\n")))

    def test_import_from_replaces_regex_module(self):
        from ghostlab.auto import recognize
        for prefix in ('from another_module import re', 'from .vendor import re', 'import re.submodule'):
            src = "import re\n" + prefix + "\ndef clean(x):return re.sub('[.]+','-',x)\n"
            self.assertEqual(list(recognize(src)), [])

    def test_generated_plans_match_real_body(self):
        from ghostlab.auto import recognize
        src="import re\ndef collapse(val):\n    return re.sub('[^a-zA-Z0-9.]+', '_', val)\n"
        obj,=recognize(src)
        for label,text in obj['site'].variants.items():
            # Only this literal fixture is executed, never project source.
            ns={};exec(text,ns);xs=['Hello A','b __ c','', 'я.А']
            self.assertEqual(obj['funcs'][label](xs),tuple(ns['collapse'](x) for x in xs))

if __name__=='__main__':unittest.main(verbosity=2)
