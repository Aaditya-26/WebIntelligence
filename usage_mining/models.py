from django.db import models

from pages.models import WebPage
from websites.models import CrawlRun


class UsageSession(models.Model):
    """Stores grouped visitor sessions associated with a CrawlRun."""

    crawl_run = models.ForeignKey(
        CrawlRun,
        on_delete=models.CASCADE,
        related_name='usage_sessions',
    )
    visitor_pseudonym = models.CharField(max_length=100)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    is_synthetic = models.BooleanField(default=True)

    class Meta:
        db_table = 'usage_sessions'
        ordering = ['-start_time']
        indexes = [
            models.Index(fields=['crawl_run', 'visitor_pseudonym'], name='idx_session_crawl_visitor'),
            models.Index(fields=['crawl_run', 'start_time'], name='idx_session_crawl_start'),
        ]

    def __str__(self):
        return f"{self.visitor_pseudonym} ({self.start_time})"


class UsageEvent(models.Model):
    """Stores individual page-visit clickstream events within a UsageSession."""

    session = models.ForeignKey(
        UsageSession,
        on_delete=models.CASCADE,
        related_name='events',
    )
    page = models.ForeignKey(
        WebPage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='usage_events',
    )
    page_url = models.TextField()
    referrer = models.TextField(blank=True, default='')
    timestamp = models.DateTimeField()

    class Meta:
        db_table = 'usage_events'
        ordering = ['timestamp']
        indexes = [
            models.Index(fields=['session', 'timestamp'], name='idx_event_session_time'),
            models.Index(fields=['timestamp'], name='idx_event_timestamp'),
        ]

    def __str__(self):
        return f"{self.session_id} -> {self.page_url}"
