import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from analysis.models import PageRankResult, TextMiningResult
from pagerank.algorithm import calculate_and_save_pagerank
from pages.models import PageLink, WebPage
from pages.pagination import paginate_items
from pages.utils import (
    build_page_label_map,
    extract_url_path,
    has_duplicate_spa_content_for_run,
)
from text_mining.analyzer import analyze_and_save_text_mining, get_crawl_text_report
from usage_mining.analyzer import analyze_usage
from usage_mining.models import UsageEvent, UsageSession
from usage_mining.sessionizer import generate_and_sessionize_clickstream
from websites.models import CrawlRun

from .reports import (
    get_adbms_sql_reports,
    get_platform_overview_counts,
)

logger = logging.getLogger(__name__)


def _render_dashboard(request, crawl_run: CrawlRun | None):
    crawl_runs = CrawlRun.objects.select_related('website').filter(status='completed').order_by('-id')
    all_runs = CrawlRun.objects.select_related('website').order_by('-created_at')[:10]
    overview = get_platform_overview_counts(crawl_run)
    sql_reports = get_adbms_sql_reports(crawl_run)

    if crawl_run is None:
        return render(
            request,
            'dashboard/dashboard.html',
            {
                'crawl_run': None,
                'crawl_runs': crawl_runs,
                'all_runs': all_runs,
                'overview': overview,
                'sql_reports': sql_reports,
                'page_matrix': [],
                'usage_report': None,
                'text_report': None,
                'is_spa_shell': False,
                'needs_analytics': False,
                'dashboard_chart_data': {
                    'pr_labels': [],
                    'pr_scores': [],
                    'visit_counts': [],
                    'kw_labels': [],
                    'kw_scores': [],
                    'depth_labels': [],
                    'depth_counts': [],
                },
            },
        )

    matrix_query = (request.GET.get('q') or '').strip()
    page_qs = (
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url', 'crawl_depth')
        .order_by('id')
    )
    if matrix_query:
        page_qs = page_qs.filter(
            Q(title__icontains=matrix_query) | Q(canonical_url__icontains=matrix_query)
        )
    page_matrix_page = paginate_items(request, page_qs, param_name='page', size_param='per_page', default_size=10)
    visible_pages = list(page_matrix_page.object_list)
    visible_ids = [p.id for p in visible_pages]
    visible_labels = build_page_label_map(visible_pages)

    pr_map = {
        r.page_id: r.pagerank_score
        for r in PageRankResult.objects.filter(crawl_run=crawl_run, page_id__in=visible_ids)
    } if visible_ids else {}
    in_deg_map = dict(
        PageLink.objects.filter(crawl_run=crawl_run, is_internal=True, target_page_id__in=visible_ids)
        .values('target_page_id')
        .annotate(c=Count('id'))
        .values_list('target_page_id', 'c')
    ) if visible_ids else {}
    visit_map = dict(
        UsageEvent.objects.filter(session__crawl_run=crawl_run, page_id__in=visible_ids)
        .values('page_id')
        .annotate(c=Count('id'))
        .values_list('page_id', 'c')
    ) if visible_ids else {}
    kw_map: dict[int, list[str]] = {}
    if visible_ids:
        for tm in TextMiningResult.objects.filter(page_id__in=visible_ids).order_by('-tfidf_score'):
            kw_map.setdefault(tm.page_id, [])
            if len(kw_map[tm.page_id]) < 4:
                kw_map[tm.page_id].append(tm.keyword)

    page_matrix_page.object_list = [
        {
            'page': p,
            'display_label': visible_labels.get(p.id, p.title or p.canonical_url),
            'in_degree': in_deg_map.get(p.id, 0),
            'pagerank_score': round(pr_map[p.id], 6) if p.id in pr_map else None,
            'visits': visit_map.get(p.id, 0),
            'top_keywords': kw_map.get(p.id, []),
        }
        for p in visible_pages
    ]

    usage_report = analyze_usage(crawl_run)
    text_report = get_crawl_text_report(crawl_run, include_page_keywords=False)
    is_spa_shell = has_duplicate_spa_content_for_run(crawl_run)
    has_pages = WebPage.objects.filter(crawl_run=crawl_run).exists()
    has_pr = PageRankResult.objects.filter(crawl_run=crawl_run).exists()
    needs_analytics = has_pages and (not has_pr or text_report.total_keyword_rows == 0)

    depth_rows = list(
        WebPage.objects.filter(crawl_run=crawl_run)
        .values('crawl_depth')
        .annotate(total=Count('id'))
        .order_by('crawl_depth')
    )

    chart_pr_rows = list(
        PageRankResult.objects.filter(crawl_run=crawl_run)
        .select_related('page')
        .only('pagerank_score', 'page__id', 'page__title', 'page__canonical_url')
        .order_by('-pagerank_score')[:12]
    )
    if chart_pr_rows:
        chart_pages = [r.page for r in chart_pr_rows]
        chart_pr_scores = [round(r.pagerank_score, 6) for r in chart_pr_rows]
    else:
        chart_pages = list(
            WebPage.objects.filter(crawl_run=crawl_run)
            .only('id', 'title', 'canonical_url')
            .order_by('id')[:12]
        )
        chart_pr_scores = [0.0 for _ in chart_pages]

    chart_ids = [p.id for p in chart_pages]
    chart_labels_map = build_page_label_map(chart_pages)
    chart_visit_map = dict(
        UsageEvent.objects.filter(session__crawl_run=crawl_run, page_id__in=chart_ids)
        .values('page_id')
        .annotate(c=Count('id'))
        .values_list('page_id', 'c')
    ) if chart_ids else {}

    pr_labels = []
    for p in chart_pages:
        lbl = chart_labels_map.get(p.id, p.title or p.canonical_url)
        title = (p.title or '').strip()
        if title and lbl != title and lbl.startswith(title):
            lbl = extract_url_path(p.canonical_url)
        pr_labels.append(lbl[:28])
    pr_scores = chart_pr_scores
    visit_counts = [chart_visit_map.get(p.id, 0) for p in chart_pages]

    def _avg_ranks(values: list[float]) -> list[float]:
        indexed = sorted(enumerate(values), key=lambda item: item[1])
        ranks = [0.0] * len(values)
        i = 0
        while i < len(indexed):
            j = i
            while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
                j += 1
            avg_rank = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                ranks[indexed[k][0]] = avg_rank
            i = j + 1
        return ranks

    # Integrated Findings Summary (Rubric Item 10) computed via small SQL aggregates
    findings = None
    if has_pages:
        top_pr_obj = (
            PageRankResult.objects.filter(crawl_run=crawl_run)
            .select_related('page')
            .only('pagerank_score', 'page__id', 'page__title', 'page__canonical_url')
            .order_by('-pagerank_score')
            .first()
        )
        if top_pr_obj is None:
            fallback_p = WebPage.objects.filter(crawl_run=crawl_run).only('id', 'title', 'canonical_url').order_by('id').first()
            top_structural_page = fallback_p
            top_structural_score = None
        else:
            top_structural_page = top_pr_obj.page
            top_structural_score = round(top_pr_obj.pagerank_score, 6)

        top_structural_indeg = PageLink.objects.filter(
            crawl_run=crawl_run, is_internal=True, target_page_id=top_structural_page.id
        ).count()

        top_vis_row = (
            UsageEvent.objects.filter(session__crawl_run=crawl_run, page_id__isnull=False)
            .values('page_id')
            .annotate(c=Count('id'))
            .order_by('-c')
            .first()
        )
        if top_vis_row:
            top_popular_page = WebPage.objects.only('id', 'title', 'canonical_url').get(id=top_vis_row['page_id'])
            top_popular_visits = top_vis_row['c']
        else:
            top_popular_page = top_structural_page
            top_popular_visits = 0

        top_tm_obj = (
            TextMiningResult.objects.filter(page__crawl_run=crawl_run)
            .select_related('page')
            .only('tfidf_score', 'keyword', 'page__id', 'page__title', 'page__canonical_url')
            .order_by('-tfidf_score')
            .first()
        )
        if top_tm_obj is not None:
            top_distinctive_page = top_tm_obj.page
            top_distinctive_kws = list(
                TextMiningResult.objects.filter(page_id=top_distinctive_page.id)
                .order_by('-tfidf_score')
                .values_list('keyword', flat=True)[:4]
            )
        else:
            top_distinctive_page = top_structural_page
            top_distinctive_kws = []

        finding_labels = build_page_label_map([top_structural_page, top_popular_page, top_distinctive_page])
        top_structural = {
            'page': top_structural_page,
            'display_label': finding_labels.get(top_structural_page.id, top_structural_page.title or top_structural_page.canonical_url),
            'pagerank_score': top_structural_score,
            'in_degree': top_structural_indeg,
        }
        top_popular = {
            'page': top_popular_page,
            'display_label': finding_labels.get(top_popular_page.id, top_popular_page.title or top_popular_page.canonical_url),
            'visits': top_popular_visits,
        }
        top_distinctive = {
            'page': top_distinctive_page,
            'display_label': finding_labels.get(top_distinctive_page.id, top_distinctive_page.title or top_distinctive_page.canonical_url),
            'top_keywords': top_distinctive_kws,
            'max_tfidf': float(top_tm_obj.tfidf_score) if top_tm_obj is not None else 0.0,
        }

        pr_pairs = dict(
            PageRankResult.objects.filter(crawl_run=crawl_run).values_list('page_id', 'pagerank_score')
        )
        vis_pairs = dict(
            UsageEvent.objects.filter(session__crawl_run=crawl_run, page_id__isnull=False)
            .values('page_id')
            .annotate(c=Count('id'))
            .values_list('page_id', 'c')
        )
        corr = None
        if len(pr_pairs) >= 3:
            pr_vals = [float(score) for score in pr_pairs.values()]
            vis_vals = [float(vis_pairs.get(pid, 0)) for pid in pr_pairs]
            if max(pr_vals) > min(pr_vals) and max(vis_vals) > min(vis_vals):
                rx = _avg_ranks(pr_vals)
                ry = _avg_ranks(vis_vals)
                mean_x = sum(rx) / len(rx)
                mean_y = sum(ry) / len(ry)
                num = sum((x - mean_x) * (y - mean_y) for x, y in zip(rx, ry))
                den_x = sum((x - mean_x) ** 2 for x in rx) ** 0.5
                den_y = sum((y - mean_y) ** 2 for y in ry) ** 0.5
                if den_x > 0 and den_y > 0:
                    corr = round(num / (den_x * den_y), 3)

        match_label = (
            'Strong' if (corr is not None and corr >= 0.6)
            else 'Moderate' if (corr is not None and corr >= 0.25)
            else 'Weak'
        )
        corr_desc = (
            f"Because r = {corr} is close to 1.0, pages with more incoming links are also getting the most visitor traffic."
            if corr is not None and corr >= 0.6
            else f"Link importance and visitor traffic show a {match_label.lower()} match (r = {corr})."
            if corr is not None
            else "Run Usage Mining and PageRank together to see whether well-linked pages match visitor traffic."
        )
        traffic_note = (
            " (simulated traffic)"
            if usage_report and usage_report.real_sessions_count == 0 and usage_report.synthetic_sessions_count > 0
            else ""
        )
        if top_structural['page'].id == top_popular['page'].id:
            lead_text = (
                f"In simple terms: '{top_structural['display_label']}' leads in both PageRank "
                f"({top_structural['pagerank_score'] or 0:.4f} from {top_structural['in_degree']} incoming links) "
                f"and visitor traffic ({top_popular['visits']} visits{traffic_note})."
            )
        else:
            lead_text = (
                f"In simple terms: '{top_structural['display_label']}' has the highest PageRank "
                f"({top_structural['pagerank_score'] or 0:.4f} from {top_structural['in_degree']} incoming links), "
                f"while '{top_popular['display_label']}' is the most visited page ({top_popular['visits']} visits{traffic_note})."
            )
        findings = {
            'top_structural': top_structural,
            'top_popular': top_popular,
            'top_distinctive': top_distinctive,
            'correlation': corr,
            'match_label': match_label,
            'summary_text': f"{lead_text} {corr_desc}",
        }

    sql_reports = {
        'depth_summary': sql_reports['depth_summary'],
        'most_linked_pages': paginate_items(request, sql_reports['most_linked_pages'], param_name='linked_page', size_param='linked_size', default_size=10),
        'most_visited_pages': paginate_items(request, sql_reports['most_visited_pages'], param_name='visited_page', size_param='visited_size', default_size=10),
    }

    kw_slice = text_report.top_corpus_keywords[:10]
    kw_labels = [row['keyword'] for row in kw_slice]
    kw_scores = [row['max_tfidf'] for row in kw_slice]

    depth_labels = [f"Depth {row['crawl_depth']}" for row in depth_rows]
    depth_counts = [int(row['total']) for row in depth_rows]

    return render(
        request,
        'dashboard/dashboard.html',
        {
            'crawl_run': crawl_run,
            'crawl_runs': crawl_runs,
            'all_runs': all_runs,
            'overview': overview,
            'sql_reports': sql_reports,
            'page_matrix': page_matrix_page,
            'matrix_query': matrix_query,
            'usage_report': usage_report,
            'text_report': text_report,
            'is_spa_shell': is_spa_shell,
            'needs_analytics': needs_analytics,
            'findings': findings,
            'dashboard_chart_data': {
                'pr_labels': pr_labels,
                'pr_scores': pr_scores,
                'visit_counts': visit_counts,
                'kw_labels': kw_labels,
                'kw_scores': kw_scores,
                'depth_labels': depth_labels,
                'depth_counts': depth_counts,
            },
        },
    )


@login_required
def dashboard_index_view(request):
    """Display the latest completed crawl run on the unified dashboard."""
    latest_run = CrawlRun.objects.filter(status='completed').order_by('-id').first()
    if latest_run:
        return redirect('dashboard:detail', crawl_run_id=latest_run.id)
    return _render_dashboard(request, None)


@login_required
def dashboard_detail_view(request, crawl_run_id):
    """Display unified analytics for a specific CrawlRun."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    return _render_dashboard(request, crawl_run)


@login_required
@require_POST
def run_all_analytics_view(request, crawl_run_id):
    """Execute PageRank, Usage Mining, and Text Mining sequentially for a CrawlRun."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    if crawl_run.status != 'completed':
        messages.error(request, f"Crawl #{crawl_run.id} must be completed before running analytics.")
        return redirect('dashboard:detail', crawl_run_id=crawl_run.id)

    ok_parts = []
    warn_parts = []

    try:
        pr_summary = calculate_and_save_pagerank(crawl_run, damping=0.85)
        ok_parts.append(f"PageRank ({pr_summary.results_saved} pages, {pr_summary.iterations} iters)")
    except Exception as exc:
        logger.exception("run_all PageRank failed for Crawl #%s", crawl_run.id)
        warn_parts.append(f"PageRank failed: {exc}")

    try:
        real_sessions_count = UsageSession.objects.filter(crawl_run=crawl_run, is_synthetic=False).count()
        if real_sessions_count > 0:
            ok_parts.append(f"Usage (preserved {real_sessions_count} uploaded real sessions)")
        else:
            usage_summary = generate_and_sessionize_clickstream(crawl_run, num_visitors=25, timeout_minutes=30)
            ok_parts.append(f"Usage ({usage_summary.sessions_created} sessions / {usage_summary.events_ingested} events)")
    except Exception as exc:
        logger.exception("run_all Usage Mining failed for Crawl #%s", crawl_run.id)
        warn_parts.append(f"Usage Mining failed: {exc}")

    try:
        text_summary = analyze_and_save_text_mining(crawl_run, top_k_per_page=15)
        ok_parts.append(f"TF-IDF ({text_summary.keywords_saved} keyword scores)")
    except Exception as exc:
        logger.exception("run_all Text Mining failed for Crawl #%s", crawl_run.id)
        warn_parts.append(f"Text Mining failed: {exc}")

    if ok_parts:
        messages.success(
            request,
            f"Analytics finished for Crawl #{crawl_run.id}: {', '.join(ok_parts)}.",
        )
    if warn_parts:
        messages.warning(
            request,
            f"Some analytics steps failed for Crawl #{crawl_run.id}: {'; '.join(warn_parts)}",
        )
    return redirect('dashboard:detail', crawl_run_id=crawl_run.id)


@login_required
def crawl_ledger_view(request, crawl_run_id):
    """Lazy-load a specific CrawlRun's Most-Visited and Most-Linked ledger via fast SQL LIMIT queries."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT ue.page_url, COUNT(*) AS total_visits
            FROM usage_events ue
            INNER JOIN usage_sessions us ON ue.session_id = us.id
            WHERE us.crawl_run_id = %s
            GROUP BY ue.page_url
            ORDER BY total_visits DESC
            LIMIT 50
            """,
            [crawl_run.id],
        )
        most_visited = [
            {'page_url': row[0], 'total_visits': int(row[1])}
            for row in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT COALESCE(NULLIF(wp.title, ''), wp.canonical_url) AS page_label, wp.canonical_url, COUNT(*) AS incoming_links
            FROM page_links pl
            INNER JOIN web_pages wp ON pl.target_page_id = wp.id
            WHERE pl.target_page_id IS NOT NULL AND wp.crawl_run_id = %s
            GROUP BY wp.id, wp.title, wp.canonical_url
            ORDER BY incoming_links DESC
            LIMIT 50
            """,
            [crawl_run.id],
        )
        most_linked = [
            {'title': row[0], 'canonical_url': row[1], 'incoming_links': int(row[2])}
            for row in cursor.fetchall()
        ]

    return JsonResponse(
        {
            'crawl_run_id': crawl_run.id,
            'website_name': crawl_run.website.name,
            'pages_crawled': crawl_run.pages_crawled,
            'most_visited': most_visited,
            'most_linked': most_linked,
        }
    )
