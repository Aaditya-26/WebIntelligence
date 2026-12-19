from django.core.management.base import BaseCommand

from websites.services import mark_stale_crawl_runs


class Command(BaseCommand):
    help = 'Mark stale running CrawlRun records as failed based on CRAWL_STALE_MINUTES.'

    def handle(self, *args, **options):
        updated = mark_stale_crawl_runs()
        self.stdout.write(self.style.SUCCESS(f'Marked {updated} stale crawl run(s) as failed.'))
