#!/usr/bin/env python3
"""Builds data/sharp_restore/picks_restore.json: the union of every GRADED Sharp Money pick row ever seen, keyed by the state key game|m|side.
--srcs is a TSV, one source per line: TIME<TAB>NAME<TAB>PATH. Each PATH is a data.json or picks_ledger.json style file ({picks:[...], sharpContext:[...]}),
taken from the sharp-history snapshots (every commit of picks_ledger.json) and from sharp-data data.json commits. When one key appears with different
contents the newest source wins, and every difference is written to --report. scripts/fetch-sharp-money.mjs mergeRestore() adds these rows to state.json
once (rows already present are never touched). Not run by any workflow: it needs git history, see docs in the PR that added it."""
import argparse, json, collections, datetime as dt

GR = (1, -1, 0)
def key(p): return f"{p['game']}|{p['m']}|{p['side']}"
def pid(p): return '|'.join(str(p.get(k)) for k in ('game', 'm', 'side', 'hline', 'line'))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--srcs', required=True); ap.add_argument('--out', required=True); ap.add_argument('--report', required=True); ap.add_argument('--version', required=True)
    a = ap.parse_args()
    srcs = []
    for l in open(a.srcs):
        l = l.strip()
        if l: t, name, path = l.split('\t'); srcs.append((t, name, path))
    srcs.sort()
    best = {}      # (part,key) -> (time,name,row)   newest graded version
    seen = collections.defaultdict(list)   # key -> [(time,name,part,row)] graded versions
    for t, name, path in srcs:
        d = json.load(open(path))
        for part in ('picks', 'sharpContext'):
            for p in d.get(part) or []:
                if p.get('result') not in GR: continue
                seen[key(p)].append((t, name, part, p))
    out = {'picks': {}, 'sharpContext': {}}
    conflicts = []; part_flip = []
    for k, vs in seen.items():
        vs.sort(key=lambda x: x[0])
        t, name, part, row = vs[-1]
        parts = {v[2] for v in vs}
        if len(parts) > 1: part_flip.append((k, sorted(parts)))
        out[part][k] = row
        diffs = collections.OrderedDict()
        for (t0, n0, pt0, r0) in vs[:-1]:
            for f in sorted(set(r0) | set(row)):
                if r0.get(f) != row.get(f): diffs.setdefault(f, []).append((n0, r0.get(f), row.get(f)))
            if pt0 != part: diffs.setdefault('<part>', []).append((n0, pt0, part))
        if diffs: conflicts.append((k, name, diffs))
    # sort keys for a stable diff
    out = {'picks': dict(sorted(out['picks'].items())), 'sharpContext': dict(sorted(out['sharpContext'].items()))}
    out = {'version': a.version, 'sources': len(srcs), 'note': 'graded pick rows only; applied once by mergeRestore() in scripts/fetch-sharp-money.mjs', **out}
    json.dump(out, open(a.out, 'w'), separators=(',', ':'), sort_keys=False)
    # report
    mat = collections.Counter(); keyfields = collections.Counter(); ex = []
    for k, name, diffs in conflicts:
        for f in diffs: mat[f] += 1
        core = [f for f in diffs if f in ('result', 'units', 'price', 'hline', 'line', 'side', 'm', 'game', 'start', 'sport', '<part>')]
        if core: ex.append((k, core, {f: diffs[f][:2] for f in core}))
    rep = {'sources': len(srcs), 'keys': len(seen), 'picks': len(out['picks']), 'sharpContext': len(out['sharpContext']),
           'keys_with_any_difference': len(conflicts), 'diff_field_counts': mat.most_common(), 'material_conflicts': len(ex), 'material': ex, 'part_flips': part_flip}
    json.dump(rep, open(a.report, 'w'), indent=1, default=str)
    print({k: v for k, v in rep.items() if k not in ('material', 'part_flips')}, 'material', len(ex), 'flips', len(part_flip))

if __name__ == '__main__': main()
