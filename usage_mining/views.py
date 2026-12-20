from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from pages.csv_utils import stream_csv_response
from pages.models import WebPage
from pages.pagination import paginate_items
from websites.models import CrawlRun

from .analyzer import analyze_usage
from .sessionizer import (
    SESSION_TIMEOUT_DEFAULT,
    SESSION_TIMEOUT_MAX,
    SESSION_TIMEOUT_MIN,
    generate_and_sessionize_clickstream,
    parse_uploaded_clickstream,
    sessionize_and_save,
)


@login_required
def usage_index_view(request):
    """Redirect to the latest completed crawl run with usage data (or latest completed)."""
    populated_run = (
        CrawlRun.objects.filter(status='completed', usage_sessions__isnull=False)
        .distinct()
        .order_by('-id')
        .first()
    )
    latest_run = populated_run or CrawlRun.objects.filter(status='completed').order_by('-id').first()
    if latest_run:
        return redirect('usage_mining:detail', crawl_run_id=latest_run.id)
    return render(
        request,
        'usage_mining/usage_analysis.html',
        {
            'crawl_run': None,
            'crawl_runs': [],
            'report': None,
            'other_populated_run': None,
            'usage_chart_data': {
                'top_labels': [],
                'top_visits': [],
                'entry_labels': [],
                'entry_counts': [],
                'exit_counts': [],
            },
        },
    )


@login_required
def usage_detail_view(request, crawl_run_id):
    """Display visitor session analytics, entry/exit pages, and navigation paths."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    crawl_runs = CrawlRun.objects.select_related('website').filter(status='completed').order_by('-id')
    source_filter = (request.GET.get('source') or 'all').lower()
    if source_filter not in ('all', 'real', 'synthetic'):
        source_filter = 'all'
    report = analyze_usage(crawl_run, source_filter=source_filter)
    other_populated_run = (
        CrawlRun.objects.filter(status='completed', usage_sessions__isnull=False)
        .exclude(pk=crawl_run.id)
        .distinct()
        .order_by('-id')
        .first()
    )

    top_slice = report.top_pages[:10]
    top_labels = [row['title'][:28] for row in top_slice]
    top_visits = [row['visits'] for row in top_slice]

    entry_map = {row['page_url']: row['count'] for row in report.entry_pages}
    exit_map = {row['page_url']: row['count'] for row in report.exit_pages}
    entry_labels = [row['title'][:28] for row in top_slice]
    entry_counts = [entry_map.get(row['page_url'], 0) for row in top_slice]
    exit_counts = [exit_map.get(row['page_url'], 0) for row in top_slice]

    pages_page_obj = paginate_items(request, report.top_pages, param_name='pages_page', size_param='pages_size', default_size=10)
    trans_page_obj = paginate_items(request, report.top_transitions, param_name='trans_page', size_param='trans_size', default_size=10)
    seq_page_obj = paginate_items(request, report.frequent_sequences, param_name='seq_page', size_param='seq_size', default_size=10)
    sessions_page_obj = paginate_items(request, report.recent_sessions, param_name='sessions_page', size_param='sessions_size', default_size=10)

    return render(
        request,
        'usage_mining/usage_analysis.html',
        {
            'crawl_run': crawl_run,
            'crawl_runs': crawl_runs,
            'report': report,
            'source_filter': source_filter,
            'num_visitors': request.session.get(f'usage_visitors_{crawl_run.id}', 25),
            'timeout_minutes': request.session.get(f'usage_timeout_{crawl_run.id}', SESSION_TIMEOUT_DEFAULT),
            'top_pages': pages_page_obj,
            'top_transitions': trans_page_obj,
            'frequent_sequences': seq_page_obj,
            'recent_sessions': sessions_page_obj,
            'other_populated_run': other_populated_run,
            'usage_chart_data': {
                'top_labels': top_labels,
                'top_visits': top_visits,
                'entry_labels': entry_labels,
                'entry_counts': entry_counts,
                'exit_counts': exit_counts,
            },
        },
    )


@login_required
@require_POST
def generate_usage_view(request, crawl_run_id):
    """Generate synthetic clickstream events, sessionize with Pandas, and save to MySQL."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)

    try:
        num_visitors = max(5, min(200, int(request.POST.get('num_visitors', 25))))
    except ValueError:
        num_visitors = 25

    try:
        timeout_minutes = max(
            SESSION_TIMEOUT_MIN,
            min(SESSION_TIMEOUT_MAX, int(request.POST.get('timeout_minutes', SESSION_TIMEOUT_DEFAULT))),
        )
    except ValueError:
        timeout_minutes = SESSION_TIMEOUT_DEFAULT

    summary = generate_and_sessionize_clickstream(
        crawl_run,
        num_visitors=num_visitors,
        timeout_minutes=timeout_minutes,
    )
    request.session[f'usage_visitors_{crawl_run.id}'] = num_visitors
    request.session[f'usage_timeout_{crawl_run.id}'] = timeout_minutes
    messages.success(
        request,
        f"Synthetic Usage Mining complete for Crawl #{crawl_run.id}: {summary.events_ingested} events "
        f"grouped into {summary.sessions_created} sessions (timeout={summary.timeout_minutes}m).",
    )
    return redirect('usage_mining:detail', crawl_run_id=crawl_run.id)


@login_required
@require_POST
def upload_usage_logs_view(request, crawl_run_id):
    """Upload a real CSV or JSON clickstream file and sessionize it into MySQL."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    uploaded_file = request.FILES.get('log_file')
    if not uploaded_file:
        messages.error(request, "Please select a .csv or .json clickstream log file to upload.")
        return redirect('usage_mining:detail', crawl_run_id=crawl_run.id)

    try:
        timeout_minutes = max(
            SESSION_TIMEOUT_MIN,
            min(SESSION_TIMEOUT_MAX, int(request.POST.get('timeout_minutes', SESSION_TIMEOUT_DEFAULT))),
        )
    except ValueError:
        timeout_minutes = SESSION_TIMEOUT_DEFAULT

    try:
        raw_events = parse_uploaded_clickstream(uploaded_file)
        summary = sessionize_and_save(
            crawl_run,
            raw_events,
            timeout_minutes=timeout_minutes,
            is_synthetic=False,
            replace_existing=True,
        )
    except ValueError as exc:
        messages.error(request, f"Upload failed: {exc}")
        return redirect('usage_mining:detail', crawl_run_id=crawl_run.id)
    except Exception as exc:
        messages.error(request, f"Could not process clickstream file: {exc}")
        return redirect('usage_mining:detail', crawl_run_id=crawl_run.id)

    messages.success(
        request,
        f"Imported real clickstream log for Crawl #{crawl_run.id}: {summary.events_ingested} events "
        f"grouped into {summary.sessions_created} real sessions.",
    )
    return redirect('usage_mining:detail', crawl_run_id=crawl_run.id)


@login_required
def download_sample_csv_view(request, crawl_run_id):
    """Download a sample CSV clickstream template populated with URLs from the CrawlRun."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    pages = list(WebPage.objects.filter(crawl_run=crawl_run).order_by('crawl_depth', 'id')[:4])
    urls = [p.canonical_url for p in pages] or [crawl_run.website.start_url]

    u0 = urls[0]
    u1 = urls[1] if len(urls) > 1 else u0
    u2 = urls[2] if len(urls) > 2 else u1

    rows = [
        ('alice', u0, 'https://google.com', '2026-12-06T10:00:00Z'),
        ('alice', u1, u0, '2026-12-06T10:03:00Z'),
        ('alice', u2, u1, '2026-12-06T10:07:00Z'),
        ('alice', u0, '', '2026-12-06T11:00:00Z'),
        ('bob', u0, '', '2026-12-06T10:15:00Z'),
        ('bob', u1, u0, '2026-12-06T10:18:00Z'),
    ]
    return stream_csv_response(
        f'sample_clickstream_crawl_{crawl_run.id}.csv',
        ['visitor_pseudonym', 'page_url', 'referrer', 'timestamp'],
        rows,
    )


def _get_source_filter(request) -> str:
    source_filter = (request.GET.get('source') or 'all').strip().lower()
    return source_filter if source_filter in ('all', 'real', 'synthetic') else 'all'


@login_required
def export_usage_pages_csv_view(request, crawl_run_id):
    """Stream Page Visit Breakdown as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    report = analyze_usage(crawl_run, source_filter=_get_source_filter(request))
    rows = (
        (r['title'], r['page_url'], r['visits'], r['unique_sessions'])
        for r in report.top_pages
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_usage_pages.csv',
        ['title', 'page_url', 'total_visits', 'unique_sessions'],
        rows,
    )


@login_required
def export_usage_transitions_csv_view(request, crawl_run_id):
    """Stream Top Navigation Transitions as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    report = analyze_usage(crawl_run, source_filter=_get_source_filter(request))
    rows = (
        (r['from_title'], r['from_url'], r['to_title'], r['to_url'], r['count'])
        for r in report.top_transitions
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_usage_transitions.csv',
        ['from_title', 'from_url', 'to_title', 'to_url', 'count'],
        rows,
    )


@login_required
def export_usage_sequences_csv_view(request, crawl_run_id):
    """Stream Frequent 3-Page Navigation Sequences as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    report = analyze_usage(crawl_run, source_filter=_get_source_filter(request))
    rows = (
        (' -> '.join(seq['steps']), seq['count'])
        for seq in report.frequent_sequences
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_usage_sequences.csv',
        ['sequence', 'occurrences'],
        rows,
    )


@login_required
def export_usage_sessions_csv_view(request, crawl_run_id):
    """Stream Recent Visitor Sessions as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    report = analyze_usage(crawl_run, source_filter=_get_source_filter(request))
    rows = (
        (
            s['id'],
            'Synthetic' if s['is_synthetic'] else 'Real Log',
            s['visitor_pseudonym'],
            s['duration_seconds'],
            s['page_count'],
            ' -> '.join(s['path']),
        )
        for s in report.recent_sessions
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_usage_sessions.csv',
        ['session_id', 'type', 'visitor_pseudonym', 'duration_seconds', 'page_count', 'navigation_path'],
        rows,
    )
