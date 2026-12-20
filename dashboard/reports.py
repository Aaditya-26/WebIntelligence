from django.db import connection

from analysis.models import TextMiningResult
from pages.models import PageLink, WebPage
from usage_mining.models import UsageEvent, UsageSession
from websites.models import CrawlRun, Website


def _dictfetchall(cursor) -> list[dict]:
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def get_adbms_sql_reports(crawl_run: CrawlRun | None = None) -> dict:
    """Execute Section 4.4 relational SQL aggregation and join queries for live display."""
    with connection.cursor() as cursor:
        if crawl_run is not None:
            cursor.execute(
                """
                SELECT w.name AS website_name, wp.crawl_run_id, COUNT(*) AS total_pages
                FROM web_pages wp
                INNER JOIN websites_crawlrun cr ON wp.crawl_run_id = cr.id
                INNER JOIN websites_website w ON cr.website_id = w.id
                WHERE wp.crawl_run_id = %s
                GROUP BY w.name, wp.crawl_run_id
                ORDER BY wp.crawl_run_id DESC
                """,
                [crawl_run.id],
            )
            pages_per_crawl = _dictfetchall(cursor)
        else:
            cursor.execute(
                """
                SELECT w.name AS website_name, wp.crawl_run_id, COUNT(*) AS total_pages
                FROM web_pages wp
                INNER JOIN websites_crawlrun cr ON wp.crawl_run_id = cr.id
                INNER JOIN websites_website w ON cr.website_id = w.id
                GROUP BY w.name, wp.crawl_run_id
                ORDER BY wp.crawl_run_id DESC
                """
            )
            pages_per_crawl = _dictfetchall(cursor)

        if crawl_run is not None:
            cursor.execute(
                """
                SELECT pl.target_page_id, wp.title, wp.canonical_url, COUNT(*) AS incoming_links
                FROM page_links pl
                INNER JOIN web_pages wp ON pl.target_page_id = wp.id
                WHERE pl.target_page_id IS NOT NULL AND wp.crawl_run_id = %s
                GROUP BY pl.target_page_id, wp.title, wp.canonical_url
                ORDER BY incoming_links DESC
                """,
                [crawl_run.id],
            )
            most_linked_pages = _dictfetchall(cursor)

            cursor.execute(
                """
                SELECT ue.page_url, COUNT(*) AS total_visits
                FROM usage_events ue
                INNER JOIN usage_sessions us ON ue.session_id = us.id
                WHERE us.crawl_run_id = %s
                GROUP BY ue.page_url
                ORDER BY total_visits DESC
                """,
                [crawl_run.id],
            )
            most_visited_pages = _dictfetchall(cursor)

            cursor.execute(
                """
                SELECT
                    wp.crawl_depth,
                    COUNT(*) AS total_pages,
                    COALESCE(ROUND(SUM(pr.pagerank_score), 6), 0) AS sum_pagerank,
                    COALESCE(ROUND(AVG(pr.pagerank_score), 6), 0) AS avg_pagerank,
                    COALESCE(SUM(uv.visits), 0) AS total_visits
                FROM web_pages wp
                LEFT JOIN pagerank_results pr
                    ON pr.page_id = wp.id AND pr.crawl_run_id = wp.crawl_run_id
                LEFT JOIN (
                    SELECT ue.page_id, COUNT(*) AS visits
                    FROM usage_events ue
                    INNER JOIN usage_sessions us ON ue.session_id = us.id
                    WHERE us.crawl_run_id = %s AND ue.page_id IS NOT NULL
                    GROUP BY ue.page_id
                ) uv ON uv.page_id = wp.id
                WHERE wp.crawl_run_id = %s
                GROUP BY wp.crawl_depth
                ORDER BY wp.crawl_depth ASC
                """,
                [crawl_run.id, crawl_run.id],
            )
            depth_summary = _dictfetchall(cursor)
        else:
            most_linked_pages = []
            most_visited_pages = []
            depth_summary = []

    return {
        'pages_per_crawl': pages_per_crawl,
        'depth_summary': depth_summary,
        'most_linked_pages': most_linked_pages,
        'most_visited_pages': most_visited_pages,
    }


def get_platform_overview_counts(crawl_run: CrawlRun | None) -> dict:
    """Return high-level platform and selected-crawl KPI counts."""
    base = {
        'total_websites': Website.objects.filter(is_active=True).count(),
        'total_crawl_runs': CrawlRun.objects.count(),
        'pages_crawled': 0,
        'total_links': 0,
        'sessions_count': 0,
        'events_count': 0,
        'keywords_count': 0,
    }
    if crawl_run is None:
        return base

    total_links = PageLink.objects.filter(crawl_run=crawl_run).count()
    internal_links = PageLink.objects.filter(crawl_run=crawl_run, is_internal=True).count()
    base.update(
        {
            'pages_crawled': WebPage.objects.filter(crawl_run=crawl_run).count(),
            'total_links': total_links,
            'internal_links': internal_links,
            'external_links': max(total_links - internal_links, 0),
            'sessions_count': UsageSession.objects.filter(crawl_run=crawl_run).count(),
            'events_count': UsageEvent.objects.filter(session__crawl_run=crawl_run).count(),
            'keywords_count': TextMiningResult.objects.filter(page__crawl_run=crawl_run).count(),
        }
    )
    return base
