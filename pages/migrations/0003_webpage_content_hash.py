import hashlib

from django.db import migrations, models


def backfill_webpage_content_hash(apps, schema_editor):
    """Backfill WebPage.content_hash in batches of 1000."""
    WebPage = apps.get_model('pages', 'WebPage')
    db_alias = schema_editor.connection.alias
    last_id = 0

    while True:
        batch = list(
            WebPage.objects.using(db_alias)
            .filter(id__gt=last_id)
            .order_by('id')
            .only('id', 'content')[:1000]
        )
        if not batch:
            break
        to_update = []
        for page in batch:
            last_id = page.id
            stripped = (page.content or '').strip()
            digest = hashlib.sha256(stripped.encode('utf-8')).hexdigest() if stripped else ''
            if page.content_hash != digest:
                page.content_hash = digest
                to_update.append(page)
        if to_update:
            WebPage.objects.using(db_alias).bulk_update(to_update, ['content_hash'], batch_size=500)


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0002_pagelink_crawl_run'),
    ]

    operations = [
        migrations.AddField(
            model_name='webpage',
            name='content_hash',
            field=models.CharField(blank=True, default='', editable=False, max_length=64),
        ),
        migrations.RunPython(backfill_webpage_content_hash, reverse_code=migrations.RunPython.noop),
        migrations.AddIndex(
            model_name='webpage',
            index=models.Index(fields=['crawl_run', 'content_hash'], name='idx_webpage_crawl_content_hash'),
        ),
    ]
