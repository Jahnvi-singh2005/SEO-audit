#!/usr/bin/env python3
"""
Kustodian www -> non-www migration audit.

Two modes:

  redirects   Batch-checks a list of URLs (or a sitemap) for redirect
              behaviour on both the www and non-www host. Flags chains,
              non-301/308 status codes, missing redirects (200 on www),
              and mismatched final destinations.

  scan        Fetches the sitemap + rendered non-www pages and flags any
              stray reference to the www host in: canonical tag, internal
              <a> links, hreflang, og:url/twitter:url meta, JSON-LD.

Usage:
  python www_migration_audit.py redirects --sitemap https://kustodian.life/sitemap.xml
  python www_migration_audit.py redirects --urls paths.txt
  python www_migration_audit.py scan --sitemap https://kustodian.life/sitemap.xml
  python www_migration_audit.py scan --urls paths.txt

paths.txt format: one path per line, e.g.
  /
  /blog/some-article
  /pricing

Notes:
  - This does NOT execute JavaScript. If pages are client-side rendered
    and links/canonicals are injected by JS, the scan mode will miss them
    -- in that case run it against your Flask/Render server's raw HTML
    output, or pull the rendered DOM separately (e.g. via your Playwright/
    Selenium setup) and feed that HTML in instead.
  - Respect rate limits: default is 1 request/0.3s per host, adjustable
    with --delay.
"""

import argparse
import csv
import re
import sys
import time
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

import requests
from bs4 import BeautifulSoup

WWW_HOST = "www.kustodian.life"
NONWWW_HOST = "kustodian.life"
UA = "Mozilla/5.0 (compatible; KustodianMigrationAudit/1.0)"
MAX_HOPS = 10


def get_paths_from_sitemap(sitemap_url, session):
    """Pull every <loc> path out of a sitemap (or sitemap index, one level deep)."""
    resp = session.get(sitemap_url, timeout=15, headers={"User-Agent": UA})
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text.strip() for el in root.findall(".//sm:loc", ns) if el.text]

    # If this was a sitemap index, recurse one level into child sitemaps.
    if root.tag.endswith("sitemapindex"):
        paths = []
        for child_url in locs:
            paths.extend(get_paths_from_sitemap(child_url, session))
        return paths

    paths = []
    for loc in locs:
        p = urlparse(loc)
        paths.append(p.path or "/")
    return paths, locs  # also return raw locs for the www-in-sitemap check


def get_paths_from_file(path):
    with open(path) as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


def follow_chain(url, session, delay):
    """Manually follow redirects (no auto-follow) to capture every hop + status code."""
    chain = []
    seen = set()
    current = url
    for _ in range(MAX_HOPS):
        if current in seen:
            chain.append((current, "LOOP"))
            break
        seen.add(current)
        try:
            resp = session.get(
                current, allow_redirects=False, timeout=15,
                headers={"User-Agent": UA},
            )
        except requests.RequestException as e:
            chain.append((current, f"ERROR: {e}"))
            break
        chain.append((current, resp.status_code))
        time.sleep(delay)
        if resp.status_code in (301, 302, 303, 307, 308):
            loc = resp.headers.get("Location")
            if not loc:
                break
            current = urljoin(current, loc)
            continue
        break
    return chain


def check_redirects(paths, delay, out_csv):
    session = requests.Session()
    rows = []
    for path in paths:
        www_url = f"https://{WWW_HOST}{path}"
        chain = follow_chain(www_url, session, delay)

        hops = len(chain) - 1
        statuses = [str(s) for _, s in chain]
        final_url, final_status = chain[-1]
        final_host = urlparse(final_url).netloc

        flags = []
        if isinstance(final_status, int) and final_status == 200 and final_host == WWW_HOST:
            flags.append("NOT_REDIRECTED")  # www still serves 200 directly
        if hops > 1:
            flags.append(f"CHAIN_{hops}_HOPS")
        first_status = chain[0][1]
        if isinstance(first_status, int) and first_status in (302, 303, 307):
            flags.append("TEMP_REDIRECT")  # should be 301/308 for a permanent move
        if final_host != NONWWW_HOST and final_status == 200:
            flags.append(f"UNEXPECTED_FINAL_HOST:{final_host}")
        if isinstance(final_status, int) and final_status >= 400:
            flags.append(f"BROKEN_DESTINATION_{final_status}")
        if not flags:
            flags.append("OK")

        rows.append({
            "path": path,
            "hops": hops,
            "status_chain": " -> ".join(statuses),
            "final_url": final_url,
            "flags": ";".join(flags),
        })
        print(f"{path:<50} hops={hops:<2} {' -> '.join(statuses):<20} {';'.join(flags)}")

    with open(out_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "hops", "status_chain", "final_url", "flags"])
        writer.writeheader()
        writer.writerows(rows)

    bad = [r for r in rows if r["flags"] != "OK"]
    print(f"\n{len(rows)} URLs checked, {len(bad)} flagged. Report: {out_csv}")


def scan_page_for_www(url, session, delay):
    """Fetch a non-www page and check every www-signal location."""
    issues = []
    try:
        resp = session.get(url, timeout=15, headers={"User-Agent": UA})
    except requests.RequestException as e:
        return [f"FETCH_ERROR: {e}"]
    time.sleep(delay)
    if resp.status_code != 200:
        return [f"NON_200_STATUS:{resp.status_code}"]

    soup = BeautifulSoup(resp.text, "html.parser")

    canon = soup.find("link", rel="canonical")
    if canon and canon.get("href") and WWW_HOST in canon["href"]:
        issues.append(f"CANONICAL_POINTS_TO_WWW:{canon['href']}")
    if not canon:
        issues.append("MISSING_CANONICAL_TAG")

    canon_tags = soup.find_all("link", rel="canonical")
    if len(canon_tags) > 1:
        issues.append(f"MULTIPLE_CANONICAL_TAGS:{len(canon_tags)}")

    for a in soup.find_all("a", href=True):
        if WWW_HOST in a["href"]:
            issues.append(f"INTERNAL_LINK_TO_WWW:{a['href']}")

    for tag in soup.find_all("link", rel="alternate", hreflang=True):
        if tag.get("href") and WWW_HOST in tag["href"]:
            issues.append(f"HREFLANG_POINTS_TO_WWW:{tag['href']}")

    for prop in ("og:url",):
        meta = soup.find("meta", property=prop)
        if meta and meta.get("content") and WWW_HOST in meta["content"]:
            issues.append(f"{prop.upper()}_POINTS_TO_WWW:{meta['content']}")

    for meta in soup.find_all("meta", attrs={"name": "twitter:url"}):
        if meta.get("content") and WWW_HOST in meta["content"]:
            issues.append(f"TWITTER_URL_POINTS_TO_WWW:{meta['content']}")

    for script in soup.find_all("script", type="application/ld+json"):
        if script.string and WWW_HOST in script.string:
            issues.append("JSONLD_CONTAINS_WWW")

    return issues if issues else ["OK"]


def run_scan(paths, sitemap_locs, delay, out_csv):
    session = requests.Session()
    rows = []

    # 1. sitemap itself
    if sitemap_locs:
        www_in_sitemap = [u for u in sitemap_locs if WWW_HOST in u]
        if www_in_sitemap:
            print(f"SITEMAP: {len(www_in_sitemap)} www URLs found in sitemap (should be 0)")
            for u in www_in_sitemap[:10]:
                print(f"    {u}")
        else:
            print("SITEMAP: clean, no www URLs.")

    # 2. rendered pages
    for path in paths:
        url = f"https://{NONWWW_HOST}{path}"
        issues = scan_page_for_www(url, session, delay)
        flag = "OK" if issues == ["OK"] else "ISSUES"
        rows.append({"path": path, "flag": flag, "details": " | ".join(issues)})
        print(f"{path:<50} {flag:<7} {' | '.join(issues)[:120]}")

    with open(out_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "flag", "details"])
        writer.writeheader()
        writer.writerows(rows)

    bad = [r for r in rows if r["flag"] != "OK"]
    print(f"\n{len(rows)} pages scanned, {len(bad)} with stray-www signals. Report: {out_csv}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["redirects", "scan"])
    parser.add_argument("--sitemap", help="Sitemap URL to pull paths from")
    parser.add_argument("--urls", help="Text file of paths, one per line")
    parser.add_argument("--delay", type=float, default=0.3, help="Delay between requests (seconds)")
    parser.add_argument("--out", default=None, help="Output CSV path")
    args = parser.parse_args()

    if not args.sitemap and not args.urls:
        sys.exit("Provide --sitemap or --urls")

    session = requests.Session()
    sitemap_locs = None
    if args.sitemap:
        result = get_paths_from_sitemap(args.sitemap, session)
        paths, sitemap_locs = result
    else:
        paths = get_paths_from_file(args.urls)

    if args.mode == "redirects":
        out = args.out or "redirect_audit.csv"
        check_redirects(paths, args.delay, out)
    else:
        out = args.out or "www_signal_scan.csv"
        run_scan(paths, sitemap_locs, args.delay, out)


if __name__ == "__main__":
    main()
