# Web Intelligence Platform — MCA ADBMS Project Report

## 1. System Architecture
The **Web Intelligence Platform** unifies **Web Structure Mining** (PageRank), **Web Usage Mining** (30-minute sessionization & navigation paths), and **Web Content Mining** (TF-IDF keyword extraction) over a normalized MySQL schema managed by Django 5.2.

```mermaid
flowchart LR
    U[Authenticated User] --> DJ[Django 5.2 Views & Forms]
    DJ --> CE[Crawler Engine: robots.txt + SSRF + BFS]
    CE --> DB[(MySQL 8: 8 Core Tables + View + Proc)]
    DB --> PR[PageRank Engine]
    DB --> UM[Usage Mining Engine]
    DB --> TM[Text Mining TF-IDF]
    PR & UM & TM --> DASH[Unified Dashboard & CSV Exports]
    DJ --> GUIDE[In-App Guide App]
```

## 2. Entity-Relationship Diagram
```mermaid
erDiagram
    AUTH_USER ||--o{ WEBSITES_WEBSITE : owns
    WEBSITES_WEBSITE ||--o{ WEBSITES_CRAWLRUN : has
    WEBSITES_CRAWLRUN ||--o{ WEB_PAGES : contains
    WEBSITES_CRAWLRUN ||--o{ PAGE_LINKS : scopes
    WEB_PAGES ||--o{ PAGE_LINKS : source_target
    WEBSITES_CRAWLRUN ||--o{ PAGERANK_RESULTS : ranks
    WEB_PAGES ||--o{ PAGERANK_RESULTS : scored_by
    WEBSITES_CRAWLRUN ||--o{ USAGE_SESSIONS : tracks
    USAGE_SESSIONS ||--o{ USAGE_EVENTS : emits
    WEB_PAGES ||--o{ USAGE_EVENTS : visited_in
    WEBSITES_CRAWLRUN ||--o{ TEXT_MINING_RESULTS : stores
    WEB_PAGES ||--o{ TEXT_MINING_RESULTS : keywords_for
```
Key columns added for integrity and scale: `websites_crawlrun.skip_query_urls`, `websites_crawlrun.error_summary`, `web_pages.content_hash` (SHA-256), `web_pages.url_hash` (SHA-256), and `page_links.crawl_run_id` (denormalized FK).

## 3. Core Module Flowcharts

### 3.1 BFS Crawler
```mermaid
flowchart TD
    A[Start Crawl] --> B[select_for_update + Active/Stale Guard]
    B --> C[Fetch & Parse robots.txt per RFC 9309]
    C --> D[Pop URL from BFS Queue]
    D --> E{SSRF + Redirect + Query Check}
    E -->|Blocked| D
    E -->|Valid HTML <= 2MB| F[Extract Links & Strip Boilerplate]
    F --> G[Compute content_hash & Batch Save]
    G --> H{pages < max_pages?}
    H -->|Yes| D
    H -->|No| I[Auto-Run PageRank & TF-IDF]
```

### 3.2 PageRank & Sessionization
```mermaid
flowchart LR
    P1[Internal WebPages + PageLinks] --> P2[Build Directed Graph]
    P2 --> P3["Iterative Power Method d=0.85"]
    P3 --> P4[Persist Score, In/Out Degree]
    U1[Uploaded CSV/JSON or Synthetic Walk] --> U2[Sort by Visitor + Timestamp]
    U2 --> U3[Split Session on >30 min Gap]
    U3 --> U4[SQL KPIs + Bounded 500-Session Paths]
```

## 4. Module Theory, Implementation & Results
| Module | Theory | Implementation | Result |
| :--- | :--- | :--- | :--- |
| **Crawler (`crawler_engine`)** | Breadth-First Search with politeness & SSRF defense | `run_crawl()` in `crawler_engine/crawler.py`, `BoundedSemaphore` concurrency (`CRAWL_MAX_CONCURRENT=1`), RFC 9309 `robots.py`, `skip_query_urls` persisted on `CrawlRun` | Respects `Crawl-delay`, blocks private/loopback IPs on every redirect hop, persists `error_summary` |
| **PageRank (`pagerank`)** | Iterative eigenvector centrality: $PR(u) = \frac{1-d}{N} + d \sum_{v \in B_u} \frac{PR(v)}{L(v)}$ | `pagerank/algorithm.py` power iteration + NetworkX verification + fixed 4-node worked example | Ranked nodes with SQL `RowNumber()` paging, lazy neighbor inspection, CSV export |
| **Usage Mining (`usage_mining`)** | 30-minute inactivity timeout sessionization | `usage_mining/sessionizer.py` & `analyzer.py`; real-log protection prevents synthetic overwrite | SQL-aggregated bounce rate, avg duration, top transitions, 3-step sequences |
| **Text Mining (`text_mining`)** | TF-IDF term weighting over cleaned body text | `text_mining/tfidf.py` & `analyzer.py`; boilerplate stripping, `content_hash` dedupe, `max_df` fallback | Top corpus keywords & 25-group URL sections without crashing on identical SPA shells |
| **Dashboard (`dashboard`)** | Cross-module correlation & unified intelligence | Spearman rank correlation (`scipy`/`pandas` rank) + SQL-paged matrix | Constant query count across 20 vs 200 pages; highlights structural vs popular vs distinctive pages |

## 5. ADBMS Highlights
- **Composite Indexes**: `idx_pagelink_crawl_internal(crawl_run_id, is_internal)`, `idx_pagelink_crawl_target(crawl_run_id, target_page_id)`, `idx_webpage_crawl_content_hash(crawl_run_id, content_hash)`, `idx_crawlrun_status_created(status, created_at)`.
- **MySQL View & Stored Procedure** (via migration `websites/0006_adbms_view_and_proc.py`):
  - `v_page_intelligence`: joins `web_pages`, `pagerank_results`, and a correlated `usage_events` visit count subquery.
  - `sp_crawl_summary(IN p_crawl_run_id BIGINT)`: returns pages, internal links, sessions, and keyword records in one call.
- **Transactions & Concurrency**: `transaction.atomic()` + `SELECT ... FOR UPDATE` on `Website` prevents duplicate concurrent crawls; `docs/adbms_queries.sql` includes a `START TRANSACTION` / `ROLLBACK` demo.
- **EXPLAIN Verification**: `idx_pagelink_crawl_internal` improves `page_links` lookup from `filtered=10.0` (`Using where`) to `filtered=100.0` (`key_len=9`, `ref=const,const`).

## 6. Honest Limitations
1. **100-Page Crawl Cap**: Default form limits (`max_pages <= 100`) keep classroom/demo crawls bounded.
2. **Synthetic Usage Data**: When no server log is uploaded, visits are generated via a random walk over the crawled link graph (so PageRank-vs-visits correlation is synthetic by construction; the UI labels this clearly).
3. **Static HTML Only**: `requests` + `BeautifulSoup` does not execute client-side JavaScript; SPA shells with identical HTML are deduplicated via `content_hash`.

## 7. In-App Guide
The `guide` app (`/guide/`, linked from the footer on every page) provides a 6-level learning path (L0–L5), interactive `<details>` self-checks, 10 inline SVG diagrams, live-synced Business Conditions, Glossary, Troubleshooting, and a 10-minute Demo Script.

## 8. 15 Viva Questions & Answers
1. **Why use `url_hash` (SHA-256) instead of indexing `canonical_url` directly?** MySQL InnoDB limits index prefix lengths on `VARCHAR(2048)`/`TEXT`; a fixed 64-char `CHAR(64)` SHA-256 hash enables fast exact `UNIQUE(crawl_run_id, url_hash)` enforcement.
2. **Why denormalize `crawl_run_id` onto `page_links`?** It eliminates an extra join through `web_pages` on every link count, PageRank edge load, and `sp_crawl_summary` query.
3. **How does `content_hash` help Text Mining?** Identical SPA/error pages share one `content_hash`, so TF-IDF runs once per unique text and copies keywords to duplicates, preventing `max_df` pruning crashes.
4. **How are race conditions prevented when starting a crawl?** `with transaction.atomic(): Website.objects.select_for_update().get(...)` locks the row before checking `status__in=('pending', 'running')`.
5. **What happens if the server crashes mid-crawl?** Stale `pending` (>5 min) and `running` (> `CRAWL_STALE_MINUTES`) runs are automatically marked `failed` by `mark_stale_crawl_runs`.
6. **How do you prevent SSRF attacks?** `validate_url_for_mode` resolves DNS and rejects private, loopback, link-local, and reserved IPs on the start URL and every HTTP redirect hop.
7. **How are CSV exports protected against Excel formula injection?** `pages/csv_utils.py` prefixes any cell starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`, and streams chunks via `iterator(chunk_size=2000)`.
8. **Why use Spearman correlation instead of Pearson on the dashboard?** PageRank scores and visit counts are heavily right-skewed (power-law); Spearman measures monotonic rank agreement robustly.
9. **What is the damping factor `d=0.85` in PageRank?** It models a random surfer following links 85% of the time and teleporting to a random page 15% of the time, guaranteeing convergence on dangling nodes.
10. **How does Usage Mining define a session?** Events for a `visitor_pseudonym` are sorted chronologically; a gap `> 30` minutes (configurable) starts a new session.
11. **Why is SQL-level pagination critical for scalability?** Slicing in Python (`list(qs)`) loads thousands of `WebPage.content` blobs into RAM; `defer('content')` + SQL `LIMIT/OFFSET` keeps query count and HTML size constant.
12. **What happens if `robots.txt` returns HTTP 503?** Per RFC 9309 conservative handling, `5xx` or network failure treats the site as disallowed for that run and records the reason in `error_summary`.
13. **Why use a `BoundedSemaphore` for `CRAWL_MAX_CONCURRENT`?** It caps active background crawl threads (default `1`), queuing excess runs in `pending` state without exhausting DB connections or CPU.
14. **How do you protect uploaded real clickstream logs?** `CrawlRun` checks for `is_synthetic=False` sessions before generating synthetic data so real logs are never overwritten.
15. **How is the MySQL View `v_page_intelligence` kept fast?** It uses a correlated subquery scoped by `page_id` rather than an unscoped `GROUP BY` derived table across all crawl runs.
