"""publish_sharp_data.absorb_plays writes dest only and never mutates src."""
import json, os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from publish_sharp_data import absorb_plays

class AbsorbSrc(unittest.TestCase):
    def test_absorb_does_not_mutate_src_and_keeps_tip_lock(self):
        d = tempfile.mkdtemp()
        src, dest = os.path.join(d, 'src'), os.path.join(d, 'dest')
        os.makedirs(src); os.makedirs(dest)
        src_ledger = {'v': 1, 'plays': {
            'stale': {'id': 'stale', 'firstSeen': 200, 'first': {'price': {'p': 0.57}}, 'status': 'open'},
            'ours': {'id': 'ours', 'firstSeen': 1, 'first': {'price': {'p': 0.5}}},
        }}
        dest_ledger = {'v': 1, 'plays': {
            'stale': {'id': 'stale', 'firstSeen': 100, 'first': {'price': {'p': 0.55, 'book': 'DK'}}, 'status': 'won', 'units': 0.8, 'settledAt': 300},
            'lock': {'id': 'lock', 'firstSeen': 100, 'first': {'price': {'p': 0.6}}, 'status': 'open'},
        }}
        sp, dp = os.path.join(src, 'v2_plays.json'), os.path.join(dest, 'v2_plays.json')
        json.dump(src_ledger, open(sp, 'w'))
        json.dump(dest_ledger, open(dp, 'w'))
        before = open(sp).read()
        absorb_plays(dest, src, lock_log=None, stamp_workspace=ROOT)
        self.assertEqual(open(sp).read(), before, 'src is not mutated')
        got = json.load(open(dp))
        self.assertEqual(got['plays']['stale']['first']['price']['p'], 0.55)
        self.assertEqual(got['plays']['stale']['status'], 'won')
        self.assertEqual(got['plays']['lock']['first']['price']['p'], 0.6)
        self.assertIn('ours', got['plays'])
        shutil.rmtree(d)

if __name__ == '__main__':
    unittest.main()
