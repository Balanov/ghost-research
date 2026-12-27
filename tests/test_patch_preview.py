import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

sys.path.insert(0, str(support.ROOT))
from ghostscan.langs import javascript
from ghostscan.scan import scan_language

SOURCE = '''function check(items) {
  for (const item of items) {
    if (new RegExp("abc").test(item)) return true;
  }
}
'''


class PatchPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def scan(self, files):
        report = self.root / 'report'
        for path, source in files.items():
            (self.root / path).write_bytes(source.encode())
        units = [(path, (self.root / path).read_bytes()) for path in files]
        stats, records = scan_language(javascript, units, report, limit=10)
        self.assertEqual(stats['sites'], len(files))
        self.assertEqual(set(report.glob('*.unverified.diff')),
                         {report / row['unverified_preview'] for row in records})
        return {row['path']: report / row['unverified_preview'] for row in records}

    def test_one_preview_per_site(self):
        self.assertEqual(len(self.scan({'check.js': SOURCE})), 1)

    def test_preview_applies(self):
        patch = self.scan({'check.js': SOURCE})['check.js']
        subprocess.run(['git', 'apply', str(patch)], cwd=self.root, check=True)
        result = (self.root / 'check.js').read_text(encoding='utf8')
        expected = 'const _ghost_rx_3_9 = new RegExp("abc");\n' + SOURCE.replace(
            'new RegExp("abc")', '_ghost_rx_3_9')
        self.assertEqual(result, expected)
        parsed = support.parses_with_node(result)
        if parsed is not None:
            self.assertTrue(parsed[0], parsed[1])

    def test_previews_keep_their_own_line_numbers(self):
        patches = self.scan({'first.js': SOURCE, 'second.js': '\n' * 10 + SOURCE})
        self.assertEqual(len(set(patches.values())), 2)
        for path, line, other in [('first.js', 3, 13), ('second.js', 13, 3)]:
            diff = patches[path].read_text(encoding='utf8')
            self.assertIn('--- a/' + path, diff)
            self.assertIn('+++ b/' + path, diff)
            self.assertIn('_ghost_rx_%d_9' % line, diff)
            self.assertNotIn('_ghost_rx_%d_9' % other, diff)
