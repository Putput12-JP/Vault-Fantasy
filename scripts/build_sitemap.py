#!/usr/bin/env python3
"""Write sitemap.xml from the list of public, indexable pages.

lastmod is the date of the last git commit that touched the page's own file,
so it only moves when the page does. Run from the repo root:  python3 scripts/build_sitemap.py

To list a new public page add it to PAGES. Pages that are noindex (login, record,
sharp-money, nba, track-record, admin) stay out of here and are disallowed in robots.txt
where they are directories.
"""
import subprocess, datetime, pathlib

BASE = "https://vaultfantasy.com"
# (url path, source file, changefreq, priority)
PAGES = [
    ("/", "index.html", "daily", "1.0"),
    ("/calculators.html", "calculators.html", "monthly", "0.7"),
]

def lastmod(path):
    try:
        out = subprocess.check_output(["git", "log", "-1", "--format=%cs", "--", path], text=True).strip()
        if out:
            return out
    except Exception:
        pass
    return datetime.date.today().isoformat()

rows = []
for url, src, freq, prio in PAGES:
    rows.append(f"  <url>\n    <loc>{BASE}{url}</loc>\n    <lastmod>{lastmod(src)}</lastmod>\n"
                f"    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>")
xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n"
pathlib.Path("sitemap.xml").write_text(xml)
print(xml)
