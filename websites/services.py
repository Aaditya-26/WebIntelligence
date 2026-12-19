from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .models import CrawlRun


def mark_stale_crawl_runs(website=None, stale_minutes: int | None = None) -> int:
    """Mark stale 'pending' (>5m) and 'running' (>CRAWL_STALE_MINUTES) CrawlRuns as failed."""
    now = timezone.now()
    minutes = stale_minutes if stale_minutes is not None else getattr(settings, 'CRAWL_STALE_MINUTES', 30)
    running_cutoff = now - timedelta(minutes=minutes)
    pending_cutoff = now - timedelta(minutes=5)

    base_qs = CrawlRun.objects.all()
    if website is not None:
        base_qs = base_qs.filter(website=website)

    pending_marked = base_qs.filter(status='pending', created_at__lt=pending_cutoff).update(
        status='failed',
        completed_at=now,
        error_summary='Marked failed after exceeding 5-minute queue wait limit.',
    )

    running_marked = base_qs.filter(status='running').filter(
        Q(started_at__isnull=False, started_at__lt=running_cutoff)
        | Q(started_at__isnull=True, created_at__lt=running_cutoff)
    ).update(
        status='failed',
        completed_at=now,
        error_summary=f'Marked failed after exceeding {minutes}-minute runtime limit.',
    )
    return pending_marked + running_marked
