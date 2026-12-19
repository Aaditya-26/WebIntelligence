from django.contrib import admin

from .models import PageRankResult, TextMiningResult


@admin.register(PageRankResult)
class PageRankResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'crawl_run', 'page', 'pagerank_score', 'in_degree', 'out_degree', 'calculated_at')
    list_filter = ('crawl_run',)
    search_fields = ('page__title', 'page__canonical_url')


@admin.register(TextMiningResult)
class TextMiningResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'page', 'keyword', 'term_frequency', 'tfidf_score', 'calculated_at')
    search_fields = ('keyword', 'page__title', 'page__canonical_url')
