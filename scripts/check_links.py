#!/usr/bin/env python3
"""Link checker for the public Vault pages (stdlib only).

  python3 scripts/check_links.py                 internal files + external URLs
  python3 scripts/check_links.py --internal-only no network (used on pull requests)

Checks
  1. Internal href/src targets exist as files in the repo (root-relative or relative).
  2. External http(s) links answer. Only a clear dead link (404, 410, DNS failure) fails;
     403, 429, 999 and timeouts are reported as warnings because many sites block bots.
  3. 404.html's APP_ROUTES covers every slug and page id the app router can produce,
     so a new app page cannot silently turn into a "not found".

Links built at runtime (template strings, concatenation) are skipped on purpose.
Exit code 1 when anything is hard-broken.
"""
import re, sys, json, socket, pathlib, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ["index.html", "calculators.html", "login.html", "products.html", "privacy.html", "terms.html", "404.html"]
SKIP_PREFIX = ("#", "javascript:", "mailto:", "tel:", "data:", "blob:", "sms:")
DYNAMIC = ("${", "'+", '"+', "+'", '+"', "{{", "<%", "%7B", "\\")
ATTR = re.compile(r'''\b(?:href|src)\s*=\s*(["'])(.*?)\1''', re.I | re.S)
UA = {"User-Agent": "Mozilla/5.0 (compatible; VaultLinkCheck/1.0)"}

def extract(path):
    text = path.read_text(errors="ignore")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # ignore commented-out markup
    found = {}
    for m in ATTR.finditer(text):
        u = m.group(2).strip()
        if not u or u.startswith(SKIP_PREFIX) or any(d in u for d in DYNAMIC) or re.search(r"[\s'\"]", u):
            continue
        if re.search(r'rel\s*=\s*["\'](?:preconnect|dns-prefetch)', text[max(0, m.start() - 80):m.end() + 40]):
            continue  # origin hints are not pages and often answer 404
        # an <img> with an onerror handler swaps in an embedded copy, so a missing file is
        # not broken for the visitor (it costs one wasted 404 per load)
        fallback = "onerror=" in text[m.start():m.start() + 400]
        found[u] = found.get(u, False) or fallback
    return found

def check_internal(page, url):
    p = urllib.parse.urlparse(url)
    if p.scheme in ("http", "https"):
        if p.netloc.lower().removeprefix("www.") != "vaultfantasy.com":
            return None
        rel = p.path
    elif p.scheme:
        return None
    else:
        rel = p.path
        if not rel:
            return None
    rel = urllib.parse.unquote(rel)
    if rel in ("/", ""):
        return None
    rooted = rel.startswith("/") or p.scheme in ("http", "https")
    target = (ROOT / rel.lstrip("/")) if rooted else ((ROOT / page).parent / rel)
    target = target.resolve()
    if target.is_dir():
        target = target / "index.html"
    if target.exists():
        return None
    # app routes are served by 404.html -> index.html, so they are fine
    seg = rel.strip("/").lower()
    if seg in app_routes():
        return None
    return f"missing file: {url}"

_routes = None
def app_routes():
    global _routes
    if _routes is None:
        html = (ROOT / "404.html").read_text()
        m = re.search(r"APP_ROUTES\s*=\s*\[(.*?)\]", html, re.S)
        _routes = set(re.findall(r"'([^']+)'", m.group(1))) if m else set()
    return _routes

def check_external(url):
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=UA, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return ("ok", r.status)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                if method == "HEAD":
                    continue  # some servers 404 a HEAD; confirm with GET
                return ("dead", e.code)
            if e.code in (405, 501) and method == "HEAD":
                continue
            return ("warn", e.code)
        except (socket.timeout, TimeoutError):
            return ("warn", "timeout")
        except urllib.error.URLError as e:
            reason = str(getattr(e, "reason", e))
            if "Name or service not known" in reason or "nodename nor servname" in reason or "getaddrinfo" in reason:
                return ("dead", "dns")
            return ("warn", reason[:60])
        except Exception as e:
            return ("warn", str(e)[:60])
    return ("warn", "unknown")

def check_route_drift():
    """APP_ROUTES in 404.html must include every router slug and page id."""
    idx = (ROOT / "index.html").read_text(errors="ignore")
    m = re.search(r"const PAGE_SLUGS\s*=\s*\{(.*?)\};", idx, re.S)
    slugs = set(re.findall(r":\s*'([^']+)'", m.group(1))) if m else set()
    keys = set(re.findall(r"(\w+)\s*:\s*'", m.group(1))) if m else set()
    pages = set(re.findall(r'id="page-([a-z0-9-]+)"', idx))
    have = app_routes()
    return sorted((slugs | keys | pages) - have)

def main():
    internal_only = "--internal-only" in sys.argv
    problems, warns, externals = [], [], {}
    for page in PAGES:
        f = ROOT / page
        if not f.exists():
            continue
        for u, fallback in sorted(extract(f).items()):
            r = check_internal(page, u)
            if r and fallback:
                warns.append(f"{page}: {r} (onerror fallback in place, still costs a 404 per load)")
            elif r:
                problems.append(f"{page}: {r}")
            p = urllib.parse.urlparse(u)
            if p.scheme in ("http", "https") and p.netloc.lower().removeprefix("www.") != "vaultfantasy.com":
                externals.setdefault(u, set()).add(page)
    drift = check_route_drift()
    if drift:
        problems.append("404.html APP_ROUTES is missing router routes: " + ", ".join(drift))
    if not internal_only:
        urls = sorted(externals)
        with ThreadPoolExecutor(max_workers=8) as ex:
            for u, (kind, code) in zip(urls, ex.map(check_external, urls)):
                where = ", ".join(sorted(externals[u]))
                if kind == "dead":
                    problems.append(f"{where}: dead link ({code}): {u}")
                elif kind == "warn":
                    warns.append(f"{where}: could not confirm ({code}): {u}")
    print(f"checked {len(PAGES)} pages, {len(externals)} external links" + (" (skipped)" if internal_only else ""))
    for w in warns:
        print("WARN ", w)
    for p in problems:
        print("BROKEN", p)
    if problems:
        sys.exit(1)
    print("no broken links")

if __name__ == "__main__":
    main()
