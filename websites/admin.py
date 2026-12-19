from django.contrib import admin

from .models import CrawlRun, Website


@admin.register(Website)
class WebsiteAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'allowed_host', 'analysis_mode', 'is_active', 'created_at')
    list_filter = ('analysis_mode', 'is_active')
    search_fields = ('name', 'start_url', 'allowed_host')
    readonly_fields = ('analysis_mode',)


@admin.register(CrawlRun)
class CrawlRunAdmin(admin.ModelAdmin):
    list_display = ('id', 'website', 'status', 'pages_crawled', 'max_pages', 'max_depth', 'started_at', 'completed_at')
    list_filter = ('status', 'website')
    search_fields = ('website__name',)
