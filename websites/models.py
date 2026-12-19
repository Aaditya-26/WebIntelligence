from django.db import models

# Create your models here.
class Website(models.Model):

    ANALYSIS_MODES = [
        ('public', 'Public Website'),
        ('demo', 'Local Demo Website'),
    ]

    name = models.CharField(max_length=200)
    start_url = models.URLField(max_length=500)
    allowed_host = models.CharField(max_length=255)

    analysis_mode = models.CharField(
        max_length=20,
        choices=ANALYSIS_MODES,
        default='public'
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class CrawlRun(models.Model):

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='crawl_runs'
    )

    max_pages = models.PositiveIntegerField(default=50)

    max_depth = models.PositiveIntegerField(default=2)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending'
    )

    started_at = models.DateTimeField(
        null=True,
        blank=True
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    pages_crawled = models.PositiveIntegerField(default=0)
    skip_query_urls = models.BooleanField(default=True)
    error_summary = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['status', 'created_at'], name='idx_crawlrun_status_created'),
        ]

    def __str__(self):
        return f"{self.website.name} - Crawl #{self.id}"
