#!/usr/bin/env python3
"""Upload a track-record dataset to the private bucket (read only by the admin-only
getRecord Cloud Function).

    python3 scripts/publish_private_record.py edge_scoreboard data/edge_scoreboard.json

Needs GOOGLE_APPLICATION_CREDENTIALS (a service account with Storage Object Admin on the
bucket) and `pip install google-cloud-storage`. With no credentials it prints a notice
and exits 0, so a workflow keeps working before the secret exists.
Exit 1 on a real failure (bad name, bad JSON, upload error).
"""
import json
import os
import sys

NAMES = ("edge_scoreboard", "paper_ledger")   # keep in sync with functions/src/lib/record.ts
BUCKET = os.environ.get("VAULT_BUCKET", "vault-fantasy.firebasestorage.app")


def main(argv):
    if len(argv) != 3 or argv[1] not in NAMES:
        print("usage: publish_private_record.py <%s> <file.json>" % "|".join(NAMES), file=sys.stderr)
        return 1
    name, path = argv[1], argv[2]
    with open(path, "rb") as fh:
        raw = fh.read()
    json.loads(raw)                     # never publish something that is not JSON
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        print("no GOOGLE_APPLICATION_CREDENTIALS: skipping private upload of %s" % name)
        return 0
    from google.cloud import storage    # imported late so the no-credentials path needs nothing
    blob = storage.Client().bucket(BUCKET).blob("private-record/%s.json" % name)
    blob.cache_control = "no-store"
    blob.upload_from_string(raw, content_type="application/json")
    print("uploaded %s (%d bytes) to gs://%s/%s" % (name, len(raw), BUCKET, blob.name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
