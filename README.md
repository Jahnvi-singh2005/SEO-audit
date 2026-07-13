# SEO-audit
Scripts to aid SEO fault identifications

-----------------------------------------------------

# kustodian_404_spider

A single-file, multi-threaded Python web crawler designed to audit site health. It crawls a target domain starting from its homepage, parses internal links, tests external outbound links, and outputs diagnostic CSV reports.

---

## Features

* **Multi-Threaded Crawling:** Powered by `ThreadPoolExecutor` and optimized with custom connection pooling (`requests.Session` + `HTTPAdapter`).
* **Source Attribution:** Tracks the exact parent pages (inlinks) pointing to any broken URL.
* **Next.js Soft-Error Detection:** Catches Next.js error fallbacks (status `200` containing `NEXT_HTTP_ERROR_FALLBACK` or `__next_error__`).
* **Sitemap Cross-Referencing:** Automatically fetches and parses nested sitemap indexes to identify orphaned pages (pages in sitemaps but unlinked on-site) or indexable pages missing from sitemaps.
* **Outbound Link Auditing:** Validates the HTTP status of all unique external URLs discovered during the crawl.
* **SEO Metadata Tracking:** Identifies `noindex` directives (in headers or HTML meta tags) and extracts canonical link elements.

---

## Installation

Install the required dependencies via `pip`:

```bash
pip install requests beautifulsoup4
```

---

## Usage

Run the script by passing the target homepage URL:

```bash
python kustodian_404_spider.py https://example.com
```

### Advanced Configuration

Increase workers and set limits for larger sites:

```bash
python kustodian_404_spider.py https://example.com --workers 20 --max-urls 3000 --timeout 15
```

### CLI Arguments

| Argument | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `url` | `str` | *Required* | Starting URL (e.g., `https://example.com`). |
| `--workers` | `int` | `10` | Number of concurrent worker threads. |
| `--max-urls` | `int` | `1500` | Maximum number of internal URLs to crawl. |
| `--timeout` | `int` | `20` | Request timeout in seconds. |

---

## Detection & Crawl Logic

### 1. Concurrency & Connection Pooling
The script mounts a customized `HTTPAdapter` configured with `Retry` to both `http://` and `https://` schemas. It automatically retries on 500, 502, 503, and 504 errors using exponential backoff to handle transient network issues.

### 2. URL Normalization
To prevent duplicate crawling of identical paths, the normalizer:
* Strips fragment identifiers (`#`).
* Strips empty trailing question marks (`?`).
* Resolves relative paths against the current base URL.
* Discards non-HTTP/HTTPS protocols (e.g., `mailto:`, `tel:`).

### 3. Next.js Fallbacks & Noindex Signals
* **Next.js Errors:** Evaluated via regex matching for `NEXT_HTTP_ERROR_FALLBACK` or `__next_error__` within the raw HTML.
* **Noindex:** Evaluated via regex scanning for `<meta name="robots" content="noindex">` and checking response headers for `X-Robots-Tag: noindex`.

---

## Reports Generated

Files are named using the sanitized target domain name (e.g., `example_com_404_report.csv`).

| File Name | Output Type | Description & Schema |
| :--- | :--- | :--- |
| **`..._404_report.csv`** | Broken URLs | Internal pages returning status >= 400, Next.js errors, or connection errors. <br> *Schema: status, url, final_url, redirects, reason, noindex, next_error, canonical, in_sitemap, linked_from_count, linked_from_sample* |
| **`..._external_links.csv`** | Outbound Links | Unique external URLs tested for status code. <br> *Schema: status, status_class, url, linked_from_count, linked_from_sample* |
| **`..._orphans.csv`** | Orphan Pages | Pages found in `sitemap.xml` that contain zero incoming internal links. <br> *Schema: status, url, final_url, in_sitemap, noindex, canonical* |
| **`..._noindex.csv`** | Blocked Pages | All healthy (2xx) internal pages marked with a `noindex` directive. <br> *Schema: status, url, final_url, x_robots, canonical, in_sitemap* |
| **`..._all_pages.csv`** | Full Log | Every crawled internal URL, including status codes, redirects, and meta-data. <br> *Schema: status, url, final_url, redirects, noindex, next_error, canonical, in_sitemap, x_robots, error* |

----------------------------

```markdown
# www_migration_audit

A Python script to validate a site's migration from `www` to `non-www`[cite: 2]. It tests redirect behaviors and scans live HTML for legacy `www` references[cite: 2].

---

## Installation

```bash
pip install requests beautifulsoup4

```

---

## Configuration

Configure the domain targets at the top of the script:

```python
WWW_HOST = "[www.yourdomain.com](https://www.yourdomain.com)"
NONWWW_HOST = "yourdomain.com"

```

---

## Usage

### 1. Redirect Audit (`redirects`)

Checks if `www` URLs route cleanly to `non-www` destinations.

```bash
# Audit paths from a sitemap
python www_migration_audit.py redirects --sitemap [https://kustodian.life/sitemap.xml](https://kustodian.life/sitemap.xml)

# Audit paths from a text file (one path per line)
python www_migration_audit.py redirects --urls paths.txt

```

### 2. HTML Signals Scan (`scan`)

Scans `non-www` pages for hardcoded `www` references in SEO/metadata and links.

```bash
# Scan pages from a sitemap
python www_migration_audit.py scan --sitemap [https://kustodian.life/sitemap.xml](https://kustodian.life/sitemap.xml)

# Scan pages from a text file
python www_migration_audit.py scan --urls paths.txt

```

### CLI Arguments

| Argument | Type | Default | Description |
| --- | --- | --- | --- |
| `mode` | `str` | *Required* | Choice of `redirects` or `scan`.

 |
| `--sitemap` | `str` | `None` | URL of the XML sitemap or sitemap index.

 |
| `--urls` | `str` | `None` | Text file of paths to test (one per line).

 |
| `--delay` | `float` | `0.3` | Request delay in seconds.

 |
| `--out` | `str` | *Auto* | Output CSV path.

 |

---

## Diagnostic Flags

### Redirect Auditing Flags

* **`NOT_REDIRECTED`**: `www` URL returned a `200 OK` directly instead of redirecting.


* **`CHAIN_X_HOPS`**: Multiple redirect hops detected.


* **`TEMP_REDIRECT`**: Temporary status code (302, 303, 307) used.


* **`UNEXPECTED_FINAL_HOST`**: Host is not the configured `non-www` domain.


* **`BROKEN_DESTINATION`**: Redirect ended in a status code >= 400.



### Signal Scanning Flags

* **`MISSING_CANONICAL_TAG`** / **`MULTIPLE_CANONICAL_TAGS`**: Canonical missing or duplicated.


* **`CANONICAL_POINTS_TO_WWW`**: Canonical points to `www` version.


* **`INTERNAL_LINK_TO_WWW`**: Anchor tag contains a `www` link.


* **`HREFLANG_POINTS_TO_WWW`**: Hreflang targets `www`.


* **`OG_URL_POINTS_TO_WWW`** / **`TWITTER_URL_POINTS_TO_WWW`**: Social meta targets `www`.


* **`JSONLD_CONTAINS_WWW`**: Schema references `www`.



```

```
