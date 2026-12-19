import hashlib

from django.db import models

from websites.models import CrawlRun


def compute_url_hash(url: str) -> str:
    """Return the SHA-256 hex digest of a canonical URL for fixed-width indexing."""
    return hashlib.sha256(url.encode('utf-8')).hexdigest()


def compute_content_hash(content: str) -> str:
    """Return the SHA-256 hex digest of stripped page text for duplicate detection."""
    normalized = (content or '').strip()
    if not normalized:
        return ''
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


class WebPage(models.Model):
    """Stores a webpage collected during a CrawlRun."""

    crawl_run = models.ForeignKey(
        CrawlRun,
        on_delete=models.CASCADE,
        related_name='pages',
    )
    url = models.TextField()
    canonical_url = models.CharField(max_length=2048)
    # SHA-256 digest enables a composite unique index with crawl_run_id within MySQL's 3072-byte InnoDB key limit.
    url_hash = models.CharField(max_length=64, editable=False)
    title = models.CharField(max_length=500, blank=True, default='')
    content = models.TextField(blank=True, default='')
    content_hash = models.CharField(max_length=64, blank=True, default='', editable=False)
    crawl_depth = models.PositiveIntegerField(default=0)
    status_code = models.PositiveIntegerField(null=True, blank=True)
    crawled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'web_pages'
        ordering = ['crawl_depth', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['crawl_run', 'url_hash'],
                name='uniq_webpage_crawl_url_hash',
            ),
        ]
        indexes = [
            models.Index(fields=['crawl_run', 'crawl_depth'], name='idx_webpage_crawl_depth'),
            models.Index(fields=['crawl_run', 'status_code'], name='idx_webpage_crawl_status'),
            models.Index(fields=['crawl_run', 'content_hash'], name='idx_webpage_crawl_content_hash'),
        ]

    def save(self, *args, **kwargs):
        if self.canonical_url:
            self.url_hash = compute_url_hash(self.canonical_url)
        self.content_hash = compute_content_hash(self.content)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title or self.canonical_url


class PageLink(models.Model):
    """Stores directed hyperlink relationships between crawled pages."""

    crawl_run = models.ForeignKey(
        CrawlRun,
        on_delete=models.CASCADE,
        related_name='links',
    )
    source_page = models.ForeignKey(
        WebPage,
        on_delete=models.CASCADE,
        related_name='outgoing_links',
    )
    target_page = models.ForeignKey(
        WebPage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='incoming_links',
    )
    target_url = models.TextField()
    anchor_text = models.CharField(max_length=500, blank=True, default='')
    is_internal = models.BooleanField(default=True)

    class Meta:
        db_table = 'page_links'
        indexes = [
            models.Index(fields=['source_page', 'is_internal'], name='idx_pagelink_source_internal'),
            models.Index(fields=['target_page'], name='idx_pagelink_target'),
            models.Index(fields=['crawl_run', 'is_internal'], name='idx_pagelink_crawl_internal'),
            models.Index(fields=['crawl_run', 'target_page'], name='idx_pagelink_crawl_target'),
        ]

    def save(self, *args, **kwargs):
        if self.crawl_run_id is None and self.source_page_id is not None:
            self.crawl_run_id = self.source_page.crawl_run_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.source_page_id} -> {self.target_url}"
