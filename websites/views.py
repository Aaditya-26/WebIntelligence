import logging
import threading

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import close_old_connections, connection, transaction
from django.db.models import Count
from django.db.models.functions import Left
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from crawler_engine.crawler import run_crawl
from pagerank.algorithm import calculate_and_save_pagerank
from pages.csv_utils import stream_csv_response
from pages.models import PageLink, WebPage
from pages.pagination import paginate_items
from pages.utils import build_page_label_map, has_duplicate_spa_content_for_run
from text_mining.analyzer import analyze_and_save_text_mining

from .forms import CrawlRunForm, WebsiteForm
from .models import CrawlRun, Website
from .services import mark_stale_crawl_runs

logger = logging.getLogger(__name__)

_SEMAPHORE_LOCK = threading.Lock()
_CRAWL_SEMAPHORE: threading.BoundedSemaphore | None = None
_CRAWL_SEMAPHORE_LIMIT: int | None = None


def _get_crawl_semaphore() -> threading.BoundedSemaphore:
    global _CRAWL_SEMAPHORE, _CRAWL_SEMAPHORE_LIMIT
    limit = max(1, int(getattr(settings, 'CRAWL_MAX_CONCURRENT', 1)))
    with _SEMAPHORE_LOCK:
        if _CRAWL_SEMAPHORE is None or _CRAWL_SEMAPHORE_LIMIT != limit:
            _CRAWL_SEMAPHORE = threading.BoundedSemaphore(limit)
            _CRAWL_SEMAPHORE_LIMIT = limit
        return _CRAWL_SEMAPHORE


@login_required
def website_input_view(request):
    """Display website registration form, crawl launcher, and recent crawl history."""
    if request.method == 'POST':
        form = WebsiteForm(request.POST)
        if form.is_valid():
            website = form.save()
            messages.success(request, f"Registered website '{website.name}' ({website.allowed_host}).")
            return redirect('websites:website_input')
    else:
        form = WebsiteForm()

    websites_qs = Website.objects.filter(is_active=True).order_by('-created_at')
    recent_crawls_qs = CrawlRun.objects.select_related('website').order_by('-created_at')
    websites = paginate_items(
        request,
        websites_qs,
        param_name='websites_page',
        size_param='websites_size',
        default_size=5,
        size_choices=('5', '10', '20', 'all'),
    )
    recent_crawls = paginate_items(
        request,
        recent_crawls_qs,
        param_name='crawls_page',
        size_param='crawls_size',
        default_size=5,
        size_choices=('5', '10', '20', 'all'),
    )
    crawl_form = CrawlRunForm()

    return render(
        request,
        'websites/website_input.html',
        {
            'form': form,
            'crawl_form': crawl_form,
            'websites': websites,
            'websites_total': websites_qs.count(),
            'recent_crawls': recent_crawls,
        },
    )


@login_required
@require_POST
def start_crawl_view(request, website_id):
    """Create a CrawlRun for an existing Website and execute BFS crawling."""
    website = get_object_or_404(Website, pk=website_id, is_active=True)
    crawl_form = CrawlRunForm(request.POST)

    if not crawl_form.is_valid():
        messages.error(request, "Invalid crawl limits. Max pages: 1-100, max depth: 0-3.")
        return redirect('websites:website_input')

    with transaction.atomic():
        locked_website = get_object_or_404(
            Website.objects.select_for_update(),
            pk=website.pk,
            is_active=True,
        )
        mark_stale_crawl_runs(website=locked_website)
        if CrawlRun.objects.filter(website=locked_website, status__in=('pending', 'running')).exists():
            messages.warning(request, f"A crawl is already queued or running for '{locked_website.name}'. Please wait for it to finish.")
            return redirect('websites:website_input')

        crawl_run = crawl_form.save(commit=False)
        crawl_run.website = locked_website
        crawl_run.save()

    auto_analyze = request.POST.get('auto_analyze', 'on') == 'on'

    def _append_crawl_error(run_obj: CrawlRun, note: str) -> None:
        existing = (run_obj.error_summary or '').strip()
        run_obj.error_summary = f"{existing}\n{note}".strip() if existing else note
        run_obj.save(update_fields=['error_summary'])

    def _run_sync():
        summary = run_crawl(crawl_run)
        if summary.status == 'completed':
            if auto_analyze and summary.pages_crawled > 0:
                ok_parts = []
                warn_parts = []
                try:
                    pr_summary = calculate_and_save_pagerank(crawl_run, damping=0.85)
                    ok_parts.append(f"PageRank computed ({pr_summary.results_saved} nodes)")
                except Exception as exc:
                    logger.exception("Auto PageRank failed for Crawl #%s", crawl_run.id)
                    msg = f"PageRank failed: {exc}"
                    warn_parts.append(msg)
                    _append_crawl_error(crawl_run, msg)

                try:
                    tm_summary = analyze_and_save_text_mining(crawl_run, top_k_per_page=15)
                    ok_parts.append(f"{tm_summary.keywords_saved} TF-IDF keywords extracted")
                except Exception as exc:
                    logger.exception("Auto Text Mining failed for Crawl #%s", crawl_run.id)
                    msg = f"Text Mining failed: {exc}"
                    warn_parts.append(msg)
                    _append_crawl_error(crawl_run, msg)

                if ok_parts:
                    messages.success(
                        request,
                        f"Crawl #{crawl_run.id} completed: {summary.pages_crawled} pages crawled, "
                        f"{summary.links_recorded} links recorded, {', '.join(ok_parts)}.",
                    )
                else:
                    messages.success(
                        request,
                        f"Crawl #{crawl_run.id} completed: {summary.pages_crawled} pages crawled, "
                        f"{summary.links_recorded} links recorded.",
                    )
                if warn_parts:
                    messages.warning(
                        request,
                        f"Crawl #{crawl_run.id} completed, but some auto-analytics failed: {'; '.join(warn_parts)}",
                    )
            else:
                messages.success(
                    request,
                    f"Crawl #{crawl_run.id} completed: {summary.pages_crawled} pages crawled, "
                    f"{summary.links_recorded} links recorded.",
                )
        else:
            messages.error(
                request,
                f"Crawl #{crawl_run.id} failed: {'; '.join(summary.errors) or 'Unknown error'}",
            )

    def _background_worker(run_id: int, run_auto: bool) -> None:
        sem = _get_crawl_semaphore()
        sem.acquire()
        try:
            close_old_connections()
            CrawlRun.objects.filter(pk=run_id, status='pending').update(status='running')
            run_obj = CrawlRun.objects.select_related('website').get(pk=run_id)
            summary = run_crawl(run_obj)
            if summary.status == 'completed' and run_auto and summary.pages_crawled > 0:
                try:
                    calculate_and_save_pagerank(run_obj, damping=0.85)
                except Exception as exc:
                    logger.exception("Background Auto PageRank failed for Crawl #%s", run_id)
                    _append_crawl_error(run_obj, f"PageRank failed: {exc}")
                try:
                    analyze_and_save_text_mining(run_obj, top_k_per_page=15)
                except Exception as exc:
                    logger.exception("Background Auto Text Mining failed for Crawl #%s", run_id)
                    _append_crawl_error(run_obj, f"Text Mining failed: {exc}")
        except Exception as exc:
            logger.exception("Background crawl worker failed for Crawl #%s", run_id)
            CrawlRun.objects.filter(pk=run_id).update(
                status='failed',
                completed_at=timezone.now(),
                error_summary=f"Background crawl failed: {exc}",
            )
        finally:
            sem.release()
            connection.close()

    if getattr(settings, 'CRAWL_SYNC', False):
        _run_sync()
    else:
        thread = threading.Thread(
            target=_background_worker,
            args=(crawl_run.id, auto_analyze),
            daemon=True,
        )
        thread.start()
        messages.info(request, f"Crawl #{crawl_run.id} queued in the background. Progress updates automatically.")

    return redirect('websites:crawl_results', crawl_run_id=crawl_run.id)


@login_required
def crawl_status_view(request, crawl_run_id):
    """Return live CrawlRun progress JSON for background crawl polling."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    return JsonResponse(
        {
            'id': crawl_run.id,
            'status': crawl_run.status,
            'status_label': 'Queued' if crawl_run.status == 'pending' else crawl_run.get_status_display(),
            'queued': crawl_run.status == 'pending',
            'pages_crawled': crawl_run.pages_crawled,
            'max_pages': crawl_run.max_pages,
            'error_summary': crawl_run.error_summary or '',
        }
    )


@login_required
@require_POST
def edit_website_view(request, website_id):
    """Update an existing Website's name and start URL."""
    website = get_object_or_404(Website, pk=website_id, is_active=True)
    old_host = (website.allowed_host or '').lower()
    form = WebsiteForm(request.POST, instance=website)
    if form.is_valid():
        new_host = (form.cleaned_data.get('allowed_host') or '').lower()
        if new_host != old_host and website.crawl_runs.exists():
            messages.error(
                request,
                f"Cannot change host from '{old_host}' to '{new_host}' because crawl runs already exist for this website.",
            )
            return redirect('websites:website_input')
        updated = form.save()
        messages.success(request, f"Updated website '{updated.name}' ({updated.allowed_host}).")
    else:
        err = '; '.join(str(e) for errs in form.errors.values() for e in errs) or 'Invalid website details.'
        messages.error(request, f"Could not update website: {err}")
    return redirect('websites:website_input')


@login_required
@require_POST
def delete_website_view(request, website_id):
    """Delete a registered Website and its associated CrawlRuns."""
    website = get_object_or_404(Website, pk=website_id)
    name = website.name
    website.delete()
    messages.success(request, f"Removed website '{name}' and its crawl history.")
    return redirect('websites:website_input')


@login_required
def crawl_results_view(request, crawl_run_id):
    """Show crawled pages, BFS depths, extracted links, and summary metrics for a CrawlRun."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    pages_qs = (
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url', 'crawl_depth', 'status_code')
        .annotate(content_preview=Left('content', 220))
        .order_by('crawl_depth', 'id')
    )
    is_spa_shell = has_duplicate_spa_content_for_run(crawl_run)

    links = (
        PageLink.objects.filter(crawl_run=crawl_run)
        .select_related('source_page', 'target_page')
        .only(
            'id',
            'target_url',
            'anchor_text',
            'is_internal',
            'source_page__id',
            'source_page__title',
            'source_page__canonical_url',
            'target_page__id',
            'target_page__title',
            'target_page__canonical_url',
        )
        .order_by('id')
    )

    internal_links_count = PageLink.objects.filter(crawl_run=crawl_run, is_internal=True).count()
    external_links_count = PageLink.objects.filter(crawl_run=crawl_run, is_internal=False).count()
    depth_stats = WebPage.objects.filter(crawl_run=crawl_run).values('crawl_depth').annotate(page_count=Count('id')).order_by('crawl_depth')

    pages_page_obj = paginate_items(request, pages_qs, param_name='pages_page', size_param='pages_size', default_size=10)
    visible_pages = list(pages_page_obj.object_list)
    label_map = build_page_label_map(visible_pages)
    pages_page_obj.object_list = [
        {'obj': p, 'display_label': label_map.get(p.id, p.canonical_url), 'content_preview': p.content_preview}
        for p in visible_pages
    ]
    links_page_obj = paginate_items(request, links, param_name='links_page', size_param='links_size', default_size=10)

    return render(
        request,
        'websites/crawl_results.html',
        {
            'crawl_run': crawl_run,
            'pages': pages_page_obj,
            'total_pages_count': pages_page_obj.paginator.count,
            'is_spa_shell': is_spa_shell,
            'links': links_page_obj,
            'total_links_count': links_page_obj.paginator.count,
            'internal_links_count': internal_links_count,
            'external_links_count': external_links_count,
            'depth_stats': depth_stats,
        },
    )


@login_required
def export_pages_csv_view(request, crawl_run_id):
    """Stream crawled pages for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    rows = (
        WebPage.objects.filter(crawl_run=crawl_run)
        .order_by('crawl_depth', 'id')
        .values_list('id', 'crawl_depth', 'status_code', 'title', 'canonical_url')
        .iterator(chunk_size=2000)
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_pages.csv',
        ['id', 'crawl_depth', 'status_code', 'title', 'canonical_url'],
        rows,
    )


@login_required
def export_links_csv_view(request, crawl_run_id):
    """Stream extracted hyperlinks for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    rows = (
        PageLink.objects.filter(crawl_run=crawl_run)
        .select_related('source_page')
        .order_by('id')
        .values_list('source_page__canonical_url', 'target_url', 'anchor_text', 'is_internal')
        .iterator(chunk_size=2000)
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_links.csv',
        ['source_url', 'target_url', 'anchor_text', 'is_internal'],
        rows,
    )
