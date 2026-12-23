#!/usr/bin/env python3
"""Sharded store for the Polymarket ledger's pending fills (pm_ledger/pending/).

The old single pm_ledger/pending.json passed GitHub's 100 MB file limit, so the same {wallet: {condition_id: entry}} dict is now split
by wallet into shards:

  pending/<ab>.json       wallets 0xab..., ab = the first two hex chars after 0x (lower case); other wallet names go to pending/_.json
  pending/<ab>/<cd>.json  only when one shard would pass MAX_SHARD_BYTES: split again by the next two hex chars

pending/manifest.json lists exactly the valid shard paths (relative to pending/, forward slashes, sorted). It is not a shard and is never
counted as data. save_pending() is ordered so a crash at any point loses nothing and resurrects nothing:

  1. write every wanted shard (temp file plus rename)
  2. write manifest.json (temp file plus rename); this is the commit point
  3. delete shard files the manifest does not list
  4. read back and compare, then remove the legacy pending.json

A crash before step 2 leaves the old manifest in force. Shard files it does not list are ignored, so a shard that was added or is about
to be removed keeps its old state. A shard rewritten in place is already new at that point, so that part of the save can show early. A
crash during step 3 leaves stale shard files on disk, but the manifest does not list them, so load ignores them and the next save deletes
them. load_pending() reads only the manifest's shards when a manifest exists and raises if a listed shard file is missing. With no
manifest (shards from the earlier version of this PR) it reads every shard file.

load_pending() also reads a legacy pending.json (shards win on the same wallet and condition); save_pending() writes the shards and
then removes the legacy file.

usage: pm_pending_store.py migrate --root DIR [--dry-run]
       pm_pending_store.py check --root DIR
"""
import argparse, glob, hashlib, json, os, re, sys

SHARD_DIR = "pending"
MANIFEST = "manifest.json"
LEGACY = "pending.json"
MAX_SHARD_BYTES = 40_000_000
WALLET = re.compile(r"0x[0-9a-fA-F]{40}")


def shard_key(wallet):
    return wallet[2:4].lower() if WALLET.fullmatch(wallet) else "_"


def sub_key(wallet):
    return wallet[4:6].lower() if WALLET.fullmatch(wallet) else "_"


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True).encode()


def merge(into, part):
    for w, conds in part.items():
        into.setdefault(w, {}).update(conds)


def manifest_path(root):
    return os.path.join(root, SHARD_DIR, MANIFEST)


def shard_files(root):
    """Every shard file on disk (the manifest is not a shard)."""
    d = os.path.join(root, SHARD_DIR)
    found = glob.glob(os.path.join(d, "*.json")) + glob.glob(os.path.join(d, "*", "*.json"))
    return sorted(fn for fn in found if fn != manifest_path(root))


def read_manifest(root):
    """Absolute shard paths listed by the manifest, or None when there is no manifest."""
    try:
        with open(manifest_path(root)) as f:
            listed = json.load(f)["shards"]
    except FileNotFoundError:
        return None
    base = os.path.join(root, SHARD_DIR)
    out = []
    for rel in listed:
        parts = rel.split("/")
        if rel.startswith("/") or ".." in parts or "" in parts:
            raise RuntimeError("pending manifest lists an invalid shard path: %r" % rel)
        out.append(os.path.join(base, *parts))
    return out


def write_manifest(root, rels):
    path = manifest_path(root)
    data = dumps(dict(shards=sorted(r.replace(os.sep, "/") for r in rels)))
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def load_shards(root):
    listed = read_manifest(root)
    if listed is None:
        listed = shard_files(root)
    else:
        missing = [os.path.relpath(fn, root) for fn in listed if not os.path.exists(fn)]
        if missing:
            raise RuntimeError("pending manifest lists missing shard files: %s" % ", ".join(missing))
    out = {}
    for fn in listed:
        with open(fn) as f:
            merge(out, json.load(f))
    return out


def load_pending(root):
    out = {}
    legacy = os.path.join(root, LEGACY)
    if os.path.exists(legacy):
        with open(legacy) as f:
            merge(out, json.load(f))
    merge(out, load_shards(root))
    return out


def plan(pend):
    """{path relative to pending/: bytes} for every shard file the dict needs."""
    groups = {}
    for w, v in pend.items():
        if v:
            groups.setdefault(shard_key(w), {})[w] = v
    files = {}
    for k, part in groups.items():
        data = dumps(part)
        if len(data) <= MAX_SHARD_BYTES or k == "_":
            files[k + ".json"] = data
            continue
        subs = {}
        for w, v in part.items():
            subs.setdefault(sub_key(w), {})[w] = v
        for s, sp in subs.items():
            files[os.path.join(k, s + ".json")] = dumps(sp)
    return files


def save_pending(root, pend):
    files = plan(pend)
    base = os.path.join(root, SHARD_DIR)
    os.makedirs(base, exist_ok=True)
    for rel, data in files.items():
        path = os.path.join(base, rel)
        try:
            with open(path, "rb") as f:
                if f.read() == data:
                    continue
        except FileNotFoundError:
            pass
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    write_manifest(root, files)
    want = {os.path.join(base, rel) for rel in files}
    for fn in shard_files(root):
        if fn not in want:
            os.remove(fn)
            sub = os.path.dirname(fn)
            if sub != base and not os.listdir(sub):
                os.rmdir(sub)
    if load_shards(root) != {w: v for w, v in pend.items() if v}:
        raise RuntimeError("pending shards read back different from the input; legacy file kept")
    legacy = os.path.join(root, LEGACY)
    if os.path.exists(legacy):
        os.remove(legacy)


# ---------- cli ----------

def counts(pend):
    pairs = [e for v in pend.values() for e in v.values()]
    return dict(wallets=len(pend), pairs=len(pairs),
                fills=sum(len(e["fills"]) for e in pairs if isinstance(e, dict) and e.get("fills")),
                fills_null=sum(1 for e in pairs if isinstance(e, dict) and e.get("fills") is None))


def digest(pend):
    return hashlib.sha256(dumps(pend)).hexdigest()


def report_files(root):
    sizes = {fn: os.path.getsize(fn) for fn in shard_files(root)}
    legacy = os.path.join(root, LEGACY)
    if os.path.exists(legacy):
        sizes[legacy] = os.path.getsize(legacy)
    for fn, n in sorted(sizes.items()):
        print("  %s  %d bytes" % (os.path.relpath(fn, root), n))
    manifest = manifest_path(root)
    if os.path.exists(manifest):
        print("  %s  %d bytes (manifest, not data)" % (os.path.relpath(manifest, root), os.path.getsize(manifest)))
    print("files: %d  largest: %d bytes" % (len(sizes), max(sizes.values(), default=0)))


def cmd_check(root):
    pend = load_pending(root)
    print("counts:", counts(pend))
    print("sha256:", digest(pend))
    report_files(root)
    return 0


def cmd_migrate(root, dry_run):
    pend = load_pending(root)
    before, h0 = counts(pend), digest(pend)
    print("BEFORE", before)
    print("sha256 before:", h0)
    if dry_run:
        print("dry run: nothing written")
        report_files(root)
        return 0
    save_pending(root, pend)
    after_pend = load_pending(root)
    after, h1 = counts(after_pend), digest(after_pend)
    print("AFTER ", after)
    print("sha256 after: ", h1)
    report_files(root)
    if before != after or h0 != h1:
        print("MISMATCH between before and after", file=sys.stderr)
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate")
    m.add_argument("--root", required=True)
    m.add_argument("--dry-run", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--root", required=True)
    a = ap.parse_args()
    sys.exit(cmd_check(a.root) if a.cmd == "check" else cmd_migrate(a.root, a.dry_run))


if __name__ == "__main__":
    main()
