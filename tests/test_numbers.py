import sys, unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))

class Claims(unittest.TestCase):
    def setUp(self):
        import reproduce
        self.app=reproduce

    def test_counts_raw_pairs(self):
        report=self.app.derive()
        self.assertEqual(report['wins'],83)
        self.assertEqual(len(report['rounds']),90)
        self.assertEqual([t['pass'] for t in report['cache']],[16,17,18])
        self.assertEqual(report['calls'],[618,68])
        self.assertEqual(report['automatic'],[48,0,8256,0])
        self.assertAlmostEqual(report['swap'][0]['near']['ratio'],5.86078,places=4)
        self.assertAlmostEqual(report['swap'][0]['far']['ratio'],34.77941,places=4)

    def test_incomplete_or_duplicate_blocks_fail(self):
        row={'batch':1,'worker':1,'round':1,'stock':9,'cached':7,'grouped':6}
        for items in ([row],[row,row],[row]*90):
            with self.assertRaises(ValueError):self.app.inventory(items)

    def test_real_loss_retained(self):
        rows=self.app.derive()['rounds']
        self.assertEqual(sum(x['grouped']>=x['cached'] for x in rows),7)
        self.assertGreater(rows[5]['grouped'],rows[5]['cached'])

    def test_bib_status(self):
        text=(R/'CITATIONS.bib').read_text('utf8')
        self.assertEqual(text.count('@misc{'),3)
        self.assertNotIn('author =',text.lower())
        self.assertNotIn('doi =',text.lower())
        self.assertEqual(text.count('not peer reviewed'),3)

if __name__=='__main__':unittest.main(verbosity=2)
