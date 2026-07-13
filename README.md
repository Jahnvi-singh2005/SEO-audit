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
