from collections import Counter
from urllib.parse import urlparse

from django.db.models import Count


def extract_url_path(url: str) -> str:
    """Return the path (plus query if present) for a canonical URL."""
    parsed = urlparse(url or '')
    path = parsed.path or '/'
    if parsed.query:
        return f"{path}?{parsed.query}"
    return path


def build_page_label_map(pages) -> dict[int, str]:
    """Build distinct readable labels for pages, appending URL paths when titles repeat."""
    page_list = list(pages)
    title_counts = Counter((p.title or '').strip() for p in page_list if (p.title or '').strip())
    labels: dict[int, str] = {}

    for page in page_list:
        title = (page.title or '').strip()
        path = extract_url_path(page.canonical_url)
        if not title:
            labels[page.id] = page.canonical_url
        elif title_counts[title] > 1:
            labels[page.id] = f"{title} ({path})"
        else:
            labels[page.id] = title
    return labels


def has_duplicate_spa_content_for_run(crawl_run) -> bool:
    """Detect duplicate SPA content via a single GROUP BY content_hash query."""
    from .models import WebPage

    counts = list(
        WebPage.objects.filter(crawl_run=crawl_run)
        .exclude(content_hash='')
        .values('content_hash')
        .annotate(cnt=Count('id'))
        .order_by('-cnt')
    )
    if not counts:
        return False
    total_non_empty = sum(row['cnt'] for row in counts)
    if total_non_empty < 2:
        return False
    return counts[0]['cnt'] >= max(2, total_non_empty // 2 + 1)
