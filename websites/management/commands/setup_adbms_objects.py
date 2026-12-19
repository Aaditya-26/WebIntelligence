from django.core.management.base import BaseCommand
from django.db import connection

from websites.adbms_objects import DROP_PROC_SQL, PROC_SQL, VIEW_SQL


class Command(BaseCommand):
    help = 'Create MySQL VIEW v_page_intelligence and stored procedure sp_crawl_summary for ADBMS.'

    def handle(self, *args, **options):
        if connection.vendor != 'mysql':
            self.stdout.write(self.style.WARNING('Skipped: setup_adbms_objects is only for MySQL.'))
            return
        with connection.cursor() as cursor:
            cursor.execute(VIEW_SQL)
            cursor.execute(DROP_PROC_SQL)
            cursor.execute(PROC_SQL)
        self.stdout.write(self.style.SUCCESS('Created MySQL VIEW v_page_intelligence and PROCEDURE sp_crawl_summary.'))
