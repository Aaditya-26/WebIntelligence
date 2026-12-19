-- ============================================================================
-- ADBMS Project 7: Web Intelligence Platform
-- MySQL Verification, Relational Integrity, Joins & Aggregation Queries
-- ============================================================================

USE web_intelligence_db;

SET @crawl_run_id = 1;
SET @crawl_run_a = 1;
SET @crawl_run_b = 2;

-- 1. Verify all tables and views created by Django migrations
SHOW TABLES;

-- 2. Inspect schema definitions (Primary Keys, Foreign Keys, Data Types)
DESCRIBE websites_website;
DESCRIBE websites_crawlrun;
DESCRIBE web_pages;
DESCRIBE page_links;
DESCRIBE pagerank_results;
DESCRIBE usage_sessions;
DESCRIBE usage_events;
DESCRIBE text_mining_results;

-- 3. Verify indexes and unique constraints
SHOW INDEX FROM web_pages;
SHOW INDEX FROM page_links;
SHOW INDEX FROM pagerank_results;
SHOW INDEX FROM text_mining_results;

-- 4. Count crawled pages for the selected crawl run (Aggregation + Join)
SELECT
    w.name AS website_name,
    wp.crawl_run_id,
    COUNT(*) AS total_pages,
    MAX(wp.crawl_depth) AS max_depth_reached
FROM web_pages wp
INNER JOIN websites_crawlrun cr ON wp.crawl_run_id = cr.id
INNER JOIN websites_website w ON cr.website_id = w.id
WHERE wp.crawl_run_id = @crawl_run_id
GROUP BY w.name, wp.crawl_run_id;

-- 5. Find pages receiving the most internal incoming links (scoped to @crawl_run_id)
SELECT
    pl.target_page_id,
    wp.title,
    wp.canonical_url,
    COUNT(*) AS incoming_links
FROM page_links pl
INNER JOIN web_pages wp ON pl.target_page_id = wp.id
WHERE pl.crawl_run_id = @crawl_run_id
  AND pl.is_internal = 1
  AND pl.target_page_id IS NOT NULL
GROUP BY pl.target_page_id, wp.title, wp.canonical_url
ORDER BY incoming_links DESC
LIMIT 20;

-- 6. Find the most visited pages across visitor sessions (scoped to @crawl_run_id)
SELECT
    ue.page_url,
    COUNT(*) AS total_visits,
    COUNT(DISTINCT ue.session_id) AS unique_sessions
FROM usage_events ue
INNER JOIN usage_sessions us ON ue.session_id = us.id
WHERE us.crawl_run_id = @crawl_run_id
GROUP BY ue.page_url
ORDER BY total_visits DESC
LIMIT 20;

-- 7. Compare PageRank score vs. In-Degree for @crawl_run_id
SELECT
    wp.id AS page_id,
    wp.title,
    wp.crawl_depth,
    pr.in_degree,
    pr.out_degree,
    pr.pagerank_score
FROM pagerank_results pr
INNER JOIN web_pages wp ON pr.page_id = wp.id
WHERE pr.crawl_run_id = @crawl_run_id
ORDER BY pr.pagerank_score DESC
LIMIT 25;

-- 8. Query the ADBMS VIEW v_page_intelligence (scoped to @crawl_run_id)
SELECT
    page_id,
    website_name,
    title,
    canonical_url,
    crawl_depth,
    pagerank_score,
    in_degree,
    total_visits
FROM v_page_intelligence
WHERE crawl_run_id = @crawl_run_id
ORDER BY pagerank_score DESC, total_visits DESC
LIMIT 25;

-- 9. Call the ADBMS Stored Procedure sp_crawl_summary
CALL sp_crawl_summary(@crawl_run_id);

-- 10. (a) Orphan pages: crawled pages with zero incoming internal links in @crawl_run_id
SELECT
    wp.id AS page_id,
    wp.title,
    wp.canonical_url,
    wp.crawl_depth
FROM web_pages wp
LEFT JOIN page_links pl
    ON pl.target_page_id = wp.id
    AND pl.crawl_run_id = @crawl_run_id
    AND pl.is_internal = 1
WHERE wp.crawl_run_id = @crawl_run_id
  AND pl.id IS NULL
ORDER BY wp.crawl_depth ASC, wp.id ASC
LIMIT 50;

-- 11. (b) Crawl-vs-Crawl comparison between @crawl_run_a and @crawl_run_b
SELECT
    COALESCE(a.canonical_url, b.canonical_url) AS canonical_url,
    a.pagerank_score AS run_a_pagerank,
    b.pagerank_score AS run_b_pagerank,
    ROUND(COALESCE(b.pagerank_score, 0) - COALESCE(a.pagerank_score, 0), 8) AS pagerank_delta
FROM (
    SELECT wp.canonical_url, pr.pagerank_score
    FROM web_pages wp
    LEFT JOIN pagerank_results pr ON pr.page_id = wp.id AND pr.crawl_run_id = wp.crawl_run_id
    WHERE wp.crawl_run_id = @crawl_run_a
) a
LEFT JOIN (
    SELECT wp.canonical_url, pr.pagerank_score
    FROM web_pages wp
    LEFT JOIN pagerank_results pr ON pr.page_id = wp.id AND pr.crawl_run_id = wp.crawl_run_id
    WHERE wp.crawl_run_id = @crawl_run_b
) b ON a.canonical_url = b.canonical_url
ORDER BY ABS(COALESCE(b.pagerank_score, 0) - COALESCE(a.pagerank_score, 0)) DESC
LIMIT 25;

-- 12. (c) Transaction & Rollback demonstration (ACID atomicity)
START TRANSACTION;
UPDATE websites_crawlrun
SET error_summary = 'Rollback demo test note'
WHERE id = @crawl_run_id;
SELECT id, status, error_summary FROM websites_crawlrun WHERE id = @crawl_run_id;
ROLLBACK;
SELECT id, status, error_summary FROM websites_crawlrun WHERE id = @crawl_run_id;

-- 13. Query execution plan demonstrations (Index usage)
EXPLAIN SELECT id, title, canonical_url
FROM web_pages
WHERE crawl_run_id = @crawl_run_id AND url_hash = SHA2('http://127.0.0.1:8000/demo/', 256);

EXPLAIN SELECT pl.source_page_id, pl.target_page_id
FROM page_links pl
WHERE pl.crawl_run_id = @crawl_run_id AND pl.is_internal = 1;
