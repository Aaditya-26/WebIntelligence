from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .models import CrawlRun


def mark_stale_crawl_runs(website=None, stale_minutes: int | None = None) -> int:
    """Mark any CrawlRun stuck in 'running' beyond CRAWL_STALE_MINUTES as failed."""
    minutes = stale_minutes if stale_minutes is not None else getattr(settings, 'CRAWL_STALE_MINUTES', 30)
    cutoff = timezone.now() - timedelta(minutes=minutes)

    qs = CrawlRun.objects.filter(status='running')
    if website is not None:
        qs = qs.filter(website=website)

    stale_qs = qs.filter(
        Q(started_at__isnull=False, started_at__lt=cutoff)
        | Q(started_at__isnull=True, created_at__lt=cutoff)
    )
    return stale_qs.update(
        status='failed',
        completed_at=timezone.now(),
        error_summary=f'Marked failed after exceeding {minutes}-minute runtime limit.',
    )
