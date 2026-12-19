VIEW_SQL = """
CREATE OR REPLACE VIEW v_page_intelligence AS
SELECT
    wp.id AS page_id,
    wp.crawl_run_id,
    w.name AS website_name,
    wp.title,
    wp.canonical_url,
    wp.crawl_depth,
    COALESCE(pr.pagerank_score, 0) AS pagerank_score,
    COALESCE(pr.in_degree, 0) AS in_degree,
    (
        SELECT COUNT(*)
        FROM usage_events ue
        INNER JOIN usage_sessions us ON ue.session_id = us.id
        WHERE ue.page_id = wp.id
    ) AS total_visits
FROM web_pages wp
INNER JOIN websites_crawlrun cr ON wp.crawl_run_id = cr.id
INNER JOIN websites_website w ON cr.website_id = w.id
LEFT JOIN pagerank_results pr
    ON pr.page_id = wp.id AND pr.crawl_run_id = wp.crawl_run_id;
"""

DROP_VIEW_SQL = "DROP VIEW IF EXISTS v_page_intelligence;"
DROP_PROC_SQL = "DROP PROCEDURE IF EXISTS sp_crawl_summary;"

PROC_SQL = """
CREATE PROCEDURE sp_crawl_summary(IN p_crawl_run_id BIGINT)
BEGIN
    SELECT
        cr.id AS crawl_run_id,
        w.name AS website_name,
        cr.status,
        cr.pages_crawled,
        (SELECT COUNT(*) FROM page_links pl WHERE pl.crawl_run_id = p_crawl_run_id) AS total_links,
        (SELECT COUNT(*) FROM usage_sessions us WHERE us.crawl_run_id = p_crawl_run_id) AS total_sessions,
        (SELECT COUNT(DISTINCT tm.keyword) FROM text_mining_results tm INNER JOIN web_pages wp ON tm.page_id = wp.id WHERE wp.crawl_run_id = p_crawl_run_id) AS unique_keywords
    FROM websites_crawlrun cr
    INNER JOIN websites_website w ON cr.website_id = w.id
    WHERE cr.id = p_crawl_run_id;
END
"""
