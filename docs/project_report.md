# Web Intelligence Platform — MCA ADBMS Project Report

## 1. System Overview
The **Web Intelligence Platform** integrates Web Structure Mining (PageRank), Web Usage Mining (sessionization and navigation paths), and Web Content Mining (TF-IDF keyword extraction) on top of a relational MySQL schema managed by Django 5.2.

## 2. Database Architecture & ADBMS Features
- **Normalized Relational Schema**: 8 core tables (`websites_website`, `websites_crawlrun`, `web_pages`, `page_links`, `pagerank_results`, `usage_sessions`, `usage_events`, `text_mining_results`) with cascading foreign keys and SHA-256 `url_hash` / `content_hash` columns.
- **Composite Indexing**:
  - `idx_pagelink_crawl_internal` on `page_links(crawl_run_id, is_internal)`
  - `idx_pagelink_crawl_target` on `page_links(crawl_run_id, target_page_id)`
  - `idx_webpage_crawl_content_hash` on `web_pages(crawl_run_id, content_hash)`
  - `idx_crawlrun_status_created` on `websites_crawlrun(status, created_at)`
- **MySQL View & Stored Procedure**:
  - `v_page_intelligence` combines `web_pages`, `pagerank_results`, and a correlated `usage_events` visit subquery.
  - `sp_crawl_summary(IN p_crawl_run_id BIGINT)` returns crawl totals in a single call.
- **Verified `EXPLAIN` Improvement**: Using `idx_pagelink_crawl_internal` changes `page_links` lookup from `filtered=10.0` (`Using where`) to `filtered=100.0` (`key_len=9`, `ref=const,const`).

## 3. Mining Modules
- **PageRank**: Iterative power method (`d=0.85`) verified against NetworkX, plus a deterministic 4-node worked example.
- **Usage Mining**: Supports real CSV/JSON clickstream uploads (protected from synthetic overwrites) and SQL-aggregated KPIs with bounded Pandas path analysis (`USAGE_MAX_EVENTS=200000`).
- **Text Mining**: Strips boilerplate tags (`<nav>`, `<footer>`, non-main `<header>`/`<aside>`), deduplicates identical SPA shells by `content_hash` before TF-IDF, and falls back gracefully when `max_df` pruning leaves zero terms.
- **Unified Dashboard**: Combines all three modules using Spearman rank correlation (`r`) and database-level pagination.

## 4. Verification Summary
- **Automated Test Suite**: 53 tests passing against MySQL (`python manage.py test`), covering crawler safety, robots.txt RFC 9309, CSV formula-injection hardening, DB-level pagination query-count scaling (20 vs 200 pages), MySQL view/procedure execution, PageRank accuracy, Usage Mining capping, and TF-IDF edge cases.
