"""The Novig bot must import from the nba-snapshots recorder's sparse checkout, lazy imports included.

On Dec 21 2026, the first live night, the T-15 lock's live pass crashed on its first signed read: scripts/novig_bot/account.py imports
scripts.novig_client inside a function, and the workflow's sparse checkout did not list scripts/novig_client.py. The crash came before the
ledger was saved, so it left no record. CI uses a full checkout, so only a test that rebuilds the runner's file set can catch this.

This copies the files the workflow's sparse-checkout list matches into a temp dir, then imports every scripts.* module the bot names,
top-level or lazy, from there. run: python3 -m unittest tests.test_novig_recorder_imports
"""
import fnmatch, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests.test_lock_v2_sparse import workflow_sparse_list  # noqa: E402


def sparse_files(patterns):
    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    out = []
    for f in files:
        for p in patterns:
            p = p.lstrip('/')
            if (p.endswith('/') and f.startswith(p)) or fnmatch.fnmatch(f, p):
                out.append(f)
                break
    return out


def bot_imports():
    mods = set()
    for d in ('scripts/novig_bot', 'scripts/polymarket_bot'):
        for name in os.listdir(os.path.join(ROOT, d)):
            if not name.endswith('.py') or ' ' in name:
                continue
            src = open(os.path.join(ROOT, d, name)).read()
            mods.add('scripts.%s.%s' % (os.path.basename(d), name[:-3]))
            mods.update(re.findall(r'(?:import|from)\s+(scripts\.[\w.]+)', src))
    return sorted(m for m in mods if not m.endswith('__main__'))


class BotImportsFromRecorderCheckout(unittest.TestCase):
    def test_every_bot_import_is_checked_out(self):
        tmp = tempfile.mkdtemp(prefix='novig-sparse-')
        self.addCleanup(shutil.rmtree, tmp, True)
        for f in sparse_files(workflow_sparse_list()):
            dest = os.path.join(tmp, f)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, f), dest)
        mods = bot_imports()
        self.assertIn('scripts.novig_client', mods)
        code = 'import importlib\nfor m in %r:\n    importlib.import_module(m)\nprint("ok")' % mods
        r = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, %r)\n' % tmp + code], cwd=tmp,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])

    def test_lock_lists_the_client(self):
        sys.path.insert(0, os.path.join(ROOT, 'nba', 'scripts'))
        import lock_v2_plays
        self.assertIn('scripts/novig_client.py', lock_v2_plays.NOVIG_NEEDED)


if __name__ == '__main__':
    unittest.main()
