# ADBMS Database Objects & Index Verification

## 1. MySQL View: `v_page_intelligence`

Defined in `websites/adbms_objects.py` and applied automatically on MySQL via migration `websites/migrations/0006_adbms_view_and_proc.py` (and `python manage.py setup_adbms_objects`).

- Joins `web_pages`, `websites_crawlrun`, `websites_website`, and `pagerank_results`.
- Computes `total_visits` via a correlated subquery against `usage_events` and `usage_sessions` (`WHERE ue.page_id = wp.id`).

```sql
SELECT page_id, crawl_run_id, website_name, title, pagerank_score, in_degree, total_visits
FROM v_page_intelligence
WHERE crawl_run_id = 1
ORDER BY pagerank_score DESC
LIMIT 10;
```

## 2. Stored Procedure: `sp_crawl_summary(IN p_crawl_run_id BIGINT)`

- Returns `crawl_run_id`, `website_name`, `status`, `pages_crawled`, `total_links` (using `page_links.crawl_run_id`), `total_sessions`, and `unique_keywords` for a given `CrawlRun`.

```sql
CALL sp_crawl_summary(1);
```

## 3. `EXPLAIN` Comparison Before and After `idx_pagelink_crawl_internal`

Query tested on MySQL (`page_links` with `(crawl_run_id, is_internal)` composite index):

```sql
SELECT pl.source_page_id, pl.target_page_id
FROM page_links pl
WHERE pl.crawl_run_id = 1 AND pl.is_internal = 1;
```

### Before (`IGNORE INDEX (idx_pagelink_crawl_internal)`)

| id | select_type | table | type | possible_keys | key | key_len | ref | rows | filtered | Extra |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SIMPLE | pl | ref | idx_pagelink_crawl_target | idx_pagelink_crawl_target | 8 | const | 1 | 10.0 | Using where |

### After (`USE INDEX (idx_pagelink_crawl_internal)`)

| id | select_type | table | type | possible_keys | key | key_len | ref | rows | filtered | Extra |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SIMPLE | pl | ref | idx_pagelink_crawl_internal | idx_pagelink_crawl_internal | 9 | const,const | 1 | 100.0 | NULL |

With `idx_pagelink_crawl_internal`, MySQL matches both `crawl_run_id` and `is_internal` directly in the index (`key_len = 9`, `ref = const,const`, `filtered = 100.0`) without `Using where` post-filtering.
