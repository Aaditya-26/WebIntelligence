from django.db import migrations, models
import django.db.models.deletion


def backfill_pagelink_crawl_run(apps, schema_editor):
    """Backfill PageLink.crawl_run_id from source_page.crawl_run_id in batches of 1000."""
    PageLink = apps.get_model('pages', 'PageLink')
    WebPage = apps.get_model('pages', 'WebPage')
    db_alias = schema_editor.connection.alias

    while True:
        batch_ids = list(
            PageLink.objects.using(db_alias)
            .filter(crawl_run__isnull=True)
            .order_by('id')
            .values_list('id', flat=True)[:1000]
        )
        if not batch_ids:
            break
        crawl_subquery = WebPage.objects.using(db_alias).filter(
            pk=models.OuterRef('source_page_id')
        ).values('crawl_run_id')[:1]
        PageLink.objects.using(db_alias).filter(id__in=batch_ids).update(
            crawl_run_id=models.Subquery(crawl_subquery)
        )


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0001_initial'),
        ('websites', '0005_crawlrun_skip_query_urls'),
    ]

    operations = [
        migrations.AddField(
            model_name='pagelink',
            name='crawl_run',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='links',
                to='websites.crawlrun',
            ),
        ),
        migrations.RunPython(backfill_pagelink_crawl_run, reverse_code=migrations.RunPython.noop),
        migrations.AlterField(
            model_name='pagelink',
            name='crawl_run',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='links',
                to='websites.crawlrun',
            ),
        ),
        migrations.AddIndex(
            model_name='pagelink',
            index=models.Index(fields=['crawl_run', 'is_internal'], name='idx_pagelink_crawl_internal'),
        ),
        migrations.AddIndex(
            model_name='pagelink',
            index=models.Index(fields=['crawl_run', 'target_page'], name='idx_pagelink_crawl_target'),
        ),
    ]
