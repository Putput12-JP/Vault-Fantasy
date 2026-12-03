#!/usr/bin/env python3
"""Show the Sharp tag record on the Board (sharp-money/index.html). Idempotent. Re-run after any change to index.html from another branch.

The component is window.VaultV2.TagRecord in sharp-money/v2-pages.js (data: sharp_tag_record.json on sharp-data, built by scripts/build_sharp_tag_record.py).
This only puts it on the Board, under the signal cards and above the slate.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
IDX = sys.argv[sys.argv.index('--file') + 1] if '--file' in sys.argv else os.path.join(HERE, '..', '..', 'sharp-money', 'index.html')
s = open(IDX, encoding='utf-8').read()
new = ' window.VaultV2&&window.VaultV2.TagRecord?h(window.VaultV2.TagRecord,{sport:ss.sport}):null,\n NW?h(MvSwitch,'
old = ' NW?h(MvSwitch,'
if new in s:
    print('already patched')
else:
    assert s.count(old) == 1, 'anchor found %d times (the bundle changed)' % s.count(old)
    s = s.replace(old, new)
    open(IDX, 'w', encoding='utf-8').write(s)
    print('patched Board tag record')
