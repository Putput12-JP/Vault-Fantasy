"""The official NBA Plays set, from the same code the Plays page uses (sharp-money/v2/gates.js), not a copy of it.

official_ids(doc) runs official_set.mjs under node: the ledger rows the page's smPlaySet keeps are the ones heldBack() passes (retired nba-aplus,
rule C unders held on 3pm/reb/pts, rows with no price, early calls) minus capOut() (the rule C top 5, nba-reb-a 3, nba-m6-edge 5 and 1/player,
and the nba-7preset caps). Anything the bot trades must be in this set. If node or the script fails the answer is None and the bot trades nothing
(fail closed): a bot that cannot tell what the page shows must not guess."""
import json
import os
import subprocess

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'official_set.mjs')


def official_ids(doc, node='node', run=subprocess.run):
    """Set of play ids in the official set, or None when it cannot be computed."""
    try:
        r = run([node, SCRIPT], input=json.dumps(doc), capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return None
        return set(json.loads(r.stdout)['ids'])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None
