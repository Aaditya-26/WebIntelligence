from django.db import migrations

from websites.adbms_objects import DROP_PROC_SQL, DROP_VIEW_SQL, PROC_SQL, VIEW_SQL


def create_adbms_objects(apps, schema_editor):
    if schema_editor.connection.vendor != 'mysql':
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(VIEW_SQL)
        cursor.execute(DROP_PROC_SQL)
        cursor.execute(PROC_SQL)


def drop_adbms_objects(apps, schema_editor):
    if schema_editor.connection.vendor != 'mysql':
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(DROP_PROC_SQL)
        cursor.execute(DROP_VIEW_SQL)


class Migration(migrations.Migration):

    dependencies = [
        ('websites', '0005_crawlrun_skip_query_urls'),
        ('pages', '0002_pagelink_crawl_run'),
        ('analysis', '0001_initial'),
        ('usage_mining', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_adbms_objects, reverse_code=drop_adbms_objects),
    ]
