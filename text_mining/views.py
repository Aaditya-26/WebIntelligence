import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from analysis.models import TextMiningResult
from pages.csv_utils import stream_csv_response
from pages.models import WebPage
from pages.pagination import paginate_items
from pages.utils import build_page_label_map
from websites.models import CrawlRun

from .analyzer import (
    TOP_K_DEFAULT,
    TOP_K_MAX,
    TOP_K_MIN,
    analyze_and_save_text_mining,
    get_crawl_text_report,
)
from .tokenizer import tokenize_and_filter

logger = logging.getLogger(__name__)


@login_required
def text_index_view(request):
    """Redirect to the latest completed crawl run's text mining view."""
    latest_run = CrawlRun.objects.filter(status='completed').order_by('-id').first()
    if latest_run:
        return redirect('text_mining:detail', crawl_run_id=latest_run.id)
    return render(
        request,
        'text_mining/text_analysis.html',
        {
            'crawl_run': None,
            'crawl_runs': [],
            'report': None,
            'text_chart_data': {'keywords': [], 'scores': []},
        },
    )


@login_required
def text_detail_view(request, crawl_run_id):
    """Display TF-IDF keyword rankings per corpus and per page."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    crawl_runs = CrawlRun.objects.select_related('website').filter(status='completed').order_by('-id')
    report = get_crawl_text_report(crawl_run, include_page_keywords=False, include_topic_groups=True)

    top_slice = report.top_corpus_keywords[:15]
    chart_keywords = [row['keyword'] for row in top_slice]
    chart_tfidf = [row['max_tfidf'] for row in top_slice]

    corpus_keywords_obj = paginate_items(request, report.top_corpus_keywords, param_name='corpus_page', size_param='corpus_size', default_size=10)
    page_qs = (
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url', 'crawl_depth')
        .order_by('id')
    )
    page_keywords_obj = paginate_items(request, page_qs, param_name='page', size_param='per_page', default_size=10)

    visible_pages = list(page_keywords_obj.object_list)
    displayed_ids = [p.id for p in visible_pages]
    if displayed_ids:
        content_map = dict(
            WebPage.objects.filter(id__in=displayed_ids).values_list('id', 'content')
        )
        label_map = build_page_label_map(visible_pages)
        kw_map: dict[int, list[dict]] = {}
        for tm in TextMiningResult.objects.filter(page_id__in=displayed_ids).order_by('-tfidf_score'):
            kw_map.setdefault(tm.page_id, [])
            if len(kw_map[tm.page_id]) < 6:
                kw_map[tm.page_id].append({
                    'keyword': tm.keyword,
                    'tf': round(float(tm.term_frequency), 4),
                    'tfidf': round(float(tm.tfidf_score), 4),
                })
        page_keywords_obj.object_list = [
            {
                'page': p,
                'display_label': label_map.get(p.id, p.title or p.canonical_url),
                'keywords': kw_map.get(p.id, []),
                'token_count': len(
                    tokenize_and_filter(f"{p.title or ''} {content_map.get(p.id) or ''}")
                ),
            }
            for p in visible_pages
        ]

    return render(
        request,
        'text_mining/text_analysis.html',
        {
            'crawl_run': crawl_run,
            'crawl_runs': crawl_runs,
            'report': report,
            'corpus_keywords': corpus_keywords_obj,
            'page_keywords': page_keywords_obj,
            'text_chart_data': {'keywords': chart_keywords, 'scores': chart_tfidf},
        },
    )


@login_required
@require_POST
def run_text_mining_view(request, crawl_run_id):
    """Run text cleaning, tokenization, stop-word removal, and TF-IDF on a CrawlRun."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    try:
        top_k = max(TOP_K_MIN, min(TOP_K_MAX, int(request.POST.get('top_k', TOP_K_DEFAULT))))
    except ValueError:
        top_k = TOP_K_DEFAULT

    try:
        summary = analyze_and_save_text_mining(crawl_run, top_k_per_page=top_k)
        messages.success(
            request,
            f"Text Mining complete for Crawl #{crawl_run.id}: analyzed {summary.pages_analyzed} pages "
            f"and saved {summary.keywords_saved} TF-IDF keyword records.",
        )
    except Exception as exc:
        logger.exception("Text Mining failed for Crawl #%s", crawl_run.id)
        messages.warning(request, f"Text Mining failed for Crawl #{crawl_run.id}: {exc}")
    return redirect('text_mining:detail', crawl_run_id=crawl_run.id)


@login_required
def export_topics_csv_view(request, crawl_run_id):
    """Stream URL-section topic groups for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    report = get_crawl_text_report(crawl_run, include_page_keywords=False, include_topic_groups=True)
    rows = (
        (
            grp['section'],
            grp['page_count'],
            grp['avg_pagerank'],
            grp['total_visits'],
            ', '.join(grp['top_keywords']),
        )
        for grp in report.topic_groups
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_topic_groups.csv',
        ['url_section', 'pages', 'avg_pagerank', 'total_visits', 'representative_keywords'],
        rows,
    )


@login_required
def export_keywords_csv_view(request, crawl_run_id):
    """Stream per-page TF-IDF keyword records for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    rows = (
        TextMiningResult.objects.filter(page__crawl_run=crawl_run)
        .select_related('page')
        .order_by('page_id', '-tfidf_score')
        .values_list('page_id', 'page__title', 'page__canonical_url', 'keyword', 'term_frequency', 'tfidf_score')
        .iterator(chunk_size=2000)
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_keywords.csv',
        ['page_id', 'title', 'canonical_url', 'keyword', 'term_frequency', 'tfidf_score'],
        rows,
    )
