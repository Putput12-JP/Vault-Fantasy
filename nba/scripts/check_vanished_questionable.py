#!/usr/bin/env python3
"""prop_board.keep_vanished_questionable: a Questionable row that vanished stays Questionable, unless the player is a confirmed starter, still listed, or already in inj.
  python3 nba/scripts/check_vanished_questionable.py"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from prop_board import keep_vanished_questionable as K
ids = {'d|T|A': 1, 'd|T|B': 2, 'd|T|C': 3, 'd|T|D': 4, 'd|T|E': 5}
first = {'d|T|A': ['Questionable', 'x'], 'd|T|B': ['Questionable', 'x'], 'd|T|C': ['Out', 'x'], 'd|T|D': ['Questionable', 'x'], 'd|T|E': ['Probable', 'x']}
last = {'d|T|D': ['Available', 'x']}                 # D changed to Available: not vanished
lu = {2: ('S', 1)}                                    # B is a confirmed starter
inj = {}
K(first, last, lu, inj, ids.get)
want = {1: ('Questionable', None)}
fail = inj != want
print(inj, 'FAILED' if fail else 'ok'); sys.exit(1 if fail else 0)
