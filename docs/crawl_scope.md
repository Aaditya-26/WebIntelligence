# Crawl Scope, Safety & Politeness Policy

1. **Analysis Modes & SSRF Protection (`crawler_engine/safety.py`)**:
   - `public`: Enforces `http`/`https`, resolves DNS, and blocks loopback, private, link-local, multicast, and reserved IP ranges.
   - `demo` / `local_test`: Restricted to local/loopback test targets for deterministic integration testing.
   - Every HTTP redirect hop is validated before fetching the next target URL.

2. **Politeness (`crawler_engine/robots.py`)**:
   - Follows RFC 9309 semantics: `5xx` or network errors on `robots.txt` default to `disallow_all`; `401`/`403` disallow; `404` and other `4xx` allow.
   - Honors `Crawl-delay` directives (capped at `10.0` seconds per request).

3. **URL Normalization & Deduplication (`crawler_engine/crawler.py`)**:
   - Normalizes scheme/host case, strips URL fragments, and deduplicates `www.` vs apex hosts.
   - Resolves redirect aliases to canonical URLs before building `PageLink` edges.
   - Persists `skip_query_urls` on each `CrawlRun` so query-string trap filtering is reproducible.

4. **Background Execution & Stale Recovery**:
   - Production crawls run in a daemon `threading.Thread` (`CRAWL_SYNC=False`), updating `pages_crawled` live every 10 pages while `crawl_results.html` polls `/websites/crawls/<id>/status/` every 2 seconds.
   - An atomic `select_for_update()` guard prevents duplicate concurrent crawls on the same website, and `mark_stale_crawls` marks runs stuck longer than `CRAWL_STALE_MINUTES` (default 30) as `failed`.
