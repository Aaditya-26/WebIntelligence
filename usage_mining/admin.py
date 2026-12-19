from django.contrib import admin

from .models import UsageEvent, UsageSession


@admin.register(UsageSession)
class UsageSessionAdmin(admin.ModelAdmin):
    list_display = ('id', 'crawl_run', 'visitor_pseudonym', 'start_time', 'end_time', 'is_synthetic')
    list_filter = ('crawl_run', 'is_synthetic')
    search_fields = ('visitor_pseudonym',)


@admin.register(UsageEvent)
class UsageEventAdmin(admin.ModelAdmin):
    list_display = ('id', 'session', 'page', 'page_url', 'timestamp')
    search_fields = ('page_url', 'referrer')
