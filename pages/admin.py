from django.contrib import admin

from .models import PageLink, WebPage


@admin.register(WebPage)
class WebPageAdmin(admin.ModelAdmin):
    list_display = ('id', 'crawl_run', 'title', 'canonical_url', 'crawl_depth', 'status_code', 'crawled_at')
    list_filter = ('crawl_run', 'crawl_depth', 'status_code')
    search_fields = ('title', 'canonical_url', 'url')


@admin.register(PageLink)
class PageLinkAdmin(admin.ModelAdmin):
    list_display = ('id', 'source_page', 'target_page', 'target_url', 'anchor_text', 'is_internal')
    list_filter = ('is_internal',)
    search_fields = ('target_url', 'anchor_text')
