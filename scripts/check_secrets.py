#!/usr/bin/env python3
"""Fail if a tracked file contains something that looks like a real secret.

The repository is public, so anything committed is published. Run from the repo root:
  python3 scripts/check_secrets.py

The Firebase web API key (AIza...) is meant to ship in the page and is allowed, but only the
one key listed in ALLOWED. A different AIza key, a private key block, a Discord webhook, GitHub,
Slack, Stripe or Anthropic token, or an AWS access key fails the run.
"""
import re, subprocess, sys

ALLOWED = {"AIzaSyCzpvgL1Ez6-6T6mEewZWHMfseWizD4HWU"}  # Firebase web key for vault-fantasy (public by design)
PATTERNS = {
    "private key block": r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
    "Discord webhook": r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}",
    "GitHub token": r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}",
    "Slack token": r"\bxox[baprs]-[A-Za-z0-9-]{10,}",
    "Stripe live key": r"\b[sr]k_live_[A-Za-z0-9]{10,}",
    "Anthropic key": r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "Google API key": r"\bAIza[0-9A-Za-z_-]{35}\b",
}
SKIP_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff2", ".woff", ".pdf", ".parquet", ".lock")

files = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
bad = []
for f in files:
    if f.endswith(SKIP_SUFFIX) or f == "scripts/check_secrets.py":
        continue
    try:
        text = open(f, errors="ignore").read()
    except OSError:
        continue
    for label, pat in PATTERNS.items():
        for m in re.finditer(pat, text):
            if m.group(0) in ALLOWED:
                continue
            line = text.count("\n", 0, m.start()) + 1
            bad.append(f"{f}:{line}: {label}")
if bad:
    print("Possible secrets found (rotate the credential, then remove it):")
    print("\n".join(bad[:50]))
    sys.exit(1)
print(f"scanned {len(files)} tracked files, no secrets found")
