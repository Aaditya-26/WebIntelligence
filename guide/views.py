from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render

from crawler_engine.crawler import MAX_REDIRECTS, MAX_RESPONSE_BYTES
from crawler_engine.robots import DEFAULT_USER_AGENT, MAX_CRAWL_DELAY_SECONDS
from crawler_engine.safety import MAX_DEPTH_LIMIT, MAX_PAGES_LIMIT
from pages.pagination import PAGE_SIZE_CHOICES
from pagerank.algorithm import DAMPING_DEFAULT, DAMPING_MAX, DAMPING_MIN
from text_mining.analyzer import MAX_TOPIC_GROUPS, TOP_K_DEFAULT, TOP_K_MAX, TOP_K_MIN
from usage_mining.sessionizer import (
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_ROWS,
    SESSION_TIMEOUT_DEFAULT,
    SESSION_TIMEOUT_MAX,
    SESSION_TIMEOUT_MIN,
)

from .content import CODE_MAP_REFS, FAQ_ITEMS, GLOSSARY_TERMS, GUIDE_SECTIONS
from .diagrams import get_diagrams


def get_live_limits() -> dict:
    """Read live constants and settings so Guide documentation never drifts."""
    return {
        'max_pages_limit': MAX_PAGES_LIMIT,
        'max_depth_limit': MAX_DEPTH_LIMIT,
        'max_response_bytes': MAX_RESPONSE_BYTES,
        'max_response_mb': MAX_RESPONSE_BYTES // (1024 * 1024),
        'max_redirects': MAX_REDIRECTS,
        'max_crawl_delay_seconds': int(MAX_CRAWL_DELAY_SECONDS),
        'default_user_agent': DEFAULT_USER_AGENT,
        'crawl_stale_minutes': int(getattr(settings, 'CRAWL_STALE_MINUTES', 30)),
        'crawl_max_concurrent': int(getattr(settings, 'CRAWL_MAX_CONCURRENT', 1)),
        'crawl_sync': bool(getattr(settings, 'CRAWL_SYNC', False)),
        'allow_demo_mode': bool(getattr(settings, 'ALLOW_DEMO_MODE', False)),
        'max_upload_bytes': MAX_UPLOAD_BYTES,
        'max_upload_mb': MAX_UPLOAD_BYTES // (1024 * 1024),
        'max_upload_rows': MAX_UPLOAD_ROWS,
        'usage_max_events': int(getattr(settings, 'USAGE_MAX_EVENTS', 200000)),
        'session_timeout_default': SESSION_TIMEOUT_DEFAULT,
        'session_timeout_min': SESSION_TIMEOUT_MIN,
        'session_timeout_max': SESSION_TIMEOUT_MAX,
        'damping_default': f'{DAMPING_DEFAULT:.2f}',
        'damping_min': f'{DAMPING_MIN:.2f}',
        'damping_max': f'{DAMPING_MAX:.2f}',
        'top_k_default': TOP_K_DEFAULT,
        'top_k_min': TOP_K_MIN,
        'top_k_max': TOP_K_MAX,
        'page_size_choices': ', '.join(str(c) for c in PAGE_SIZE_CHOICES),
        'topic_groups_cap': MAX_TOPIC_GROUPS,
        'login_url': settings.LOGIN_URL,
    }


def get_business_conditions(limits: dict) -> list[dict]:
    """Return structured Business Conditions table populated from live limits."""
    return [
        {
            'rule': 'HTTP / HTTPS schemes only',
            'why': 'Prevents file://, ftp://, or javascript: scheme abuse.',
            'value': 'http, https',
            'where': 'crawler_engine.safety:validate_url_for_mode',
            'user_sees': 'Validation error on website form or blocked URL in Crawl Log.',
        },
        {
            'rule': 'Public hosts only (SSRF guard)',
            'why': 'Blocks loopback, private LAN, link-local, and metadata IPs.',
            'value': f'Public DNS IPs only (ALLOW_DEMO_MODE={limits["allow_demo_mode"]})',
            'where': 'crawler_engine.safety:validate_url_for_mode',
            'user_sees': 'Form error when saving or "blocked" entry on redirect hops.',
        },
        {
            'rule': 'robots.txt compliance & Crawl-delay',
            'why': 'Respects site crawl permissions per RFC 9309.',
            'value': f'5xx/network=disallow all; 401/403=disallow; delay <= {limits["max_crawl_delay_seconds"]}s',
            'where': 'crawler_engine.robots:RobotsChecker',
            'user_sees': 'Robots error recorded in CrawlRun error_summary.',
        },
        {
            'rule': 'Crawl page & depth limits',
            'why': 'Bounds crawl duration and storage per run.',
            'value': f'1–{limits["max_pages_limit"]} pages, depth 0–{limits["max_depth_limit"]}',
            'where': 'crawler_engine.safety:clamp_crawl_limits',
            'user_sees': 'Form rejects out-of-range limits; crawler clamps values.',
        },
        {
            'rule': 'Skip ?query URLs (crawl traps)',
            'why': 'Avoids infinite search/filter query permutations.',
            'value': 'Default True (persisted on CrawlRun.skip_query_urls)',
            'where': 'crawler_engine.crawler:WebCrawler',
            'user_sees': '"Skip traps" checkbox on launch + On/Off badge on Crawl Results.',
        },
        {
            'rule': 'Response size & redirect hop caps',
            'why': 'Protects memory from oversized downloads or redirect loops.',
            'value': f'{limits["max_response_mb"]} MB ({limits["max_response_bytes"]} bytes), max {limits["max_redirects"]} redirects',
            'where': 'crawler_engine.crawler:WebCrawler',
            'user_sees': 'Skipped page error logged in Crawl Log.',
        },
        {
            'rule': 'One active crawl per website & concurrency queue',
            'why': 'Prevents duplicate crawls on one site and caps total concurrent workers.',
            'value': f'Atomic row lock on pending/running; CRAWL_MAX_CONCURRENT = {limits["crawl_max_concurrent"]}',
            'where': 'websites.views:start_crawl_view',
            'user_sees': 'Refuses second crawl for same site; other sites wait in "Queued" (pending) state until a slot opens.',
        },
        {
            'rule': 'Stale crawl timeout',
            'why': 'Recovers runs left "running" after an unexpected crash.',
            'value': f'{limits["crawl_stale_minutes"]} minutes (CRAWL_STALE_MINUTES)',
            'where': 'websites.services:mark_stale_crawl_runs',
            'user_sees': 'Stale run marked "Failed" automatically or via mark_stale_crawls.',
        },
        {
            'rule': 'Real clickstream logs preserved',
            'why': 'Ensures uploaded server logs are never overwritten by simulation.',
            'value': 'is_synthetic=False rows kept intact',
            'where': 'usage_mining.sessionizer:generate_and_sessionize_clickstream',
            'user_sees': 'Real + Synthetic session counts shown separately.',
        },
        {
            'rule': 'Clickstream upload size & row caps',
            'why': 'Prevents memory exhaustion on malformed CSV/JSON uploads.',
            'value': f'{limits["max_upload_mb"]} MB, {limits["max_upload_rows"]} rows',
            'where': 'usage_mining.sessionizer:parse_uploaded_clickstream',
            'user_sees': 'Error flash message rejecting oversized file or row count.',
        },
        {
            'rule': 'Usage event cap & session timeout',
            'why': 'Keeps Pandas path analysis fast on large crawls.',
            'value': f'Timeout {limits["session_timeout_min"]}–{limits["session_timeout_max"]}m (default {limits["session_timeout_default"]}m); cap {limits["usage_max_events"]} events',
            'where': 'usage_mining.analyzer:analyze_usage',
            'user_sees': 'Info banner when event cap is reached (latest 500 sessions).',
        },
        {
            'rule': 'PageRank damping factor range',
            'why': 'Keeps iterative PageRank mathematically convergent.',
            'value': f'{limits["damping_min"]}–{limits["damping_max"]} (default {limits["damping_default"]})',
            'where': 'pagerank.views:run_pagerank_view',
            'user_sees': 'Error message if damping is outside valid range.',
        },
        {
            'rule': 'Text Mining top-K keywords range',
            'why': 'Controls keyword rows stored per page.',
            'value': f'{limits["top_k_min"]}–{limits["top_k_max"]} (default {limits["top_k_default"]})',
            'where': 'text_mining.views:run_text_mining_view',
            'user_sees': 'Value clamped between 5 and 30 on submit.',
        },
        {
            'rule': 'Authentication required on all routes',
            'why': 'Prevents anonymous access to crawl controls and exports.',
            'value': f'@login_required (LOGIN_URL={limits["login_url"]})',
            'where': 'websites.views:website_input_view',
            'user_sees': 'HTTP 302 redirect to /accounts/login/ when signed out.',
        },
        {
            'rule': 'CSV formula injection escaping',
            'why': 'Stops Excel/Sheets from executing = + - @ TAB CR cells.',
            'value': "Prefix leading =, +, -, @, \\t, \\r with '",
            'where': 'pages.csv_utils:sanitize_csv_cell',
            'user_sees': 'Safe literal text when opening exported CSVs.',
        },
        {
            'rule': 'Pagination & topic group caps',
            'why': 'Keeps HTML responses compact and DB queries bounded.',
            'value': f'Sizes: {limits["page_size_choices"]}; top {limits["topic_groups_cap"]} topic groups',
            'where': 'pages.pagination:paginate_items',
            'user_sees': 'Elided page window (...) and "(other N sections)" summary row.',
        },
    ]


def _base_context(active_slug: str) -> dict:
    limits = get_live_limits()
    return {
        'guide_sections': GUIDE_SECTIONS,
        'active_slug': active_slug,
        'limits': limits,
        'diagrams': get_diagrams(limits),
    }


@login_required
def guide_index_view(request):
    """Render the in-app Guide overview and 6-level learning path."""
    ctx = _base_context('overview')
    return render(request, 'guide/index.html', ctx)


@login_required
def guide_section_view(request, slug: str):
    """Render a specific Guide learning-path level or reference section."""
    valid_slugs = {s['slug']: s for s in GUIDE_SECTIONS}
    if slug not in valid_slugs:
        raise Http404('Guide section not found.')

    ctx = _base_context(slug)
    ctx['section_meta'] = valid_slugs[slug]
    if slug == 'business-conditions':
        ctx['business_conditions'] = get_business_conditions(ctx['limits'])
        return render(request, 'guide/business_conditions.html', ctx)
    if slug == 'glossary':
        ctx['glossary_terms'] = GLOSSARY_TERMS
    elif slug == 'faq':
        ctx['faq_items'] = FAQ_ITEMS
    elif slug == 'l5-engineering':
        ctx['code_map_refs'] = CODE_MAP_REFS
    return render(request, 'guide/section.html', ctx)


@login_required
def guide_print_all_view(request):
    """Render the complete Guide (all levels and reference pages) for printing / PDF export."""
    ctx = _base_context('print-all')
    ctx['business_conditions'] = get_business_conditions(ctx['limits'])
    ctx['glossary_terms'] = GLOSSARY_TERMS
    ctx['faq_items'] = FAQ_ITEMS
    ctx['code_map_refs'] = CODE_MAP_REFS
    return render(request, 'guide/print_all.html', ctx)
