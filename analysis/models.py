from decimal import Decimal

from django.db import models

from pages.models import WebPage
from websites.models import CrawlRun


class PageRankResult(models.Model):
    """Stores iterative PageRank scores and degree metrics for each crawled page."""

    crawl_run = models.ForeignKey(
        CrawlRun,
        on_delete=models.CASCADE,
        related_name='pagerank_results',
    )
    page = models.ForeignKey(
        WebPage,
        on_delete=models.CASCADE,
        related_name='pagerank_results',
    )
    pagerank_score = models.DecimalField(max_digits=18, decimal_places=12)
    in_degree = models.PositiveIntegerField(default=0)
    out_degree = models.PositiveIntegerField(default=0)
    damping_factor = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal('0.85'))
    calculated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'pagerank_results'
        ordering = ['-pagerank_score']
        constraints = [
            models.UniqueConstraint(
                fields=['crawl_run', 'page'],
                name='uniq_pagerank_crawl_page',
            ),
        ]
        indexes = [
            models.Index(fields=['crawl_run', '-pagerank_score'], name='idx_pagerank_crawl_score'),
        ]

    def __str__(self):
        return f"PR({self.page_id}) = {self.pagerank_score}"


class TextMiningResult(models.Model):
    """Stores extracted keywords, term frequency, and TF-IDF scores per page."""

    page = models.ForeignKey(
        WebPage,
        on_delete=models.CASCADE,
        related_name='text_mining_results',
    )
    keyword = models.CharField(max_length=255)
    term_frequency = models.DecimalField(max_digits=12, decimal_places=6)
    tfidf_score = models.DecimalField(max_digits=18, decimal_places=10)
    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'text_mining_results'
        ordering = ['-tfidf_score']
        constraints = [
            models.UniqueConstraint(
                fields=['page', 'keyword'],
                name='uniq_textmining_page_keyword',
            ),
        ]
        indexes = [
            models.Index(fields=['keyword'], name='idx_textmining_keyword'),
            models.Index(fields=['page', '-tfidf_score'], name='idx_textmining_page_score'),
        ]

    def __str__(self):
        return f"{self.keyword} ({self.tfidf_score})"
