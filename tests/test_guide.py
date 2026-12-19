import importlib
from pathlib import Path
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from crawler_engine.crawler import MAX_REDIRECTS, MAX_RESPONSE_BYTES
from crawler_engine.robots import MAX_CRAWL_DELAY_SECONDS
from crawler_engine.safety import MAX_DEPTH_LIMIT, MAX_PAGES_LIMIT
from guide.content import CODE_MAP_REFS, GLOSSARY_TERMS, GUIDE_SECTIONS
from pagerank.algorithm import DAMPING_DEFAULT, DAMPING_MAX, DAMPING_MIN
from text_mining.analyzer import MAX_TOPIC_GROUPS, TOP_K_DEFAULT, TOP_K_MAX, TOP_K_MIN
from usage_mining.sessionizer import (
    MAX_UPLOAD_ROWS,
    SESSION_TIMEOUT_DEFAULT,
    SESSION_TIMEOUT_MAX,
    SESSION_TIMEOUT_MIN,
)
from websites.models import CrawlRun, Website


class GuideSafetyNetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='guide_tester', password='pass12345')
        self.website = Website.objects.create(
            name='Guide Test Site',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        self.crawl_run = CrawlRun.objects.create(
            website=self.website,
            status='completed',
            max_pages=10,
            max_depth=1,
            pages_crawled=0,
        )

    def test_guide_auth_and_all_sections_render(self):
        index_url = reverse('guide:index')
        self.assertEqual(self.client.get(index_url).status_code, 302)
        for sec in GUIDE_SECTIONS:
            sec_url = reverse('guide:section', args=[sec['slug']])
            self.assertEqual(self.client.get(sec_url).status_code, 302)

        self.client.force_login(self.user)
        resp = self.client.get(index_url)
        self.assertEqual(resp.status_code, 200)
        for sec in GUIDE_SECTIONS:
            sec_url = reverse('guide:section', args=[sec['slug']])
            sec_resp = self.client.get(sec_url)
            self.assertEqual(sec_resp.status_code, 200, f'Failed section {sec["slug"]}')

    def test_footer_guide_link_present_on_all_module_pages(self):
        self.client.force_login(self.user)
        guide_url = reverse('guide:index')
        pages_to_check = [
            reverse('dashboard:detail', args=[self.crawl_run.id]),
            reverse('websites:website_input'),
            reverse('pagerank:detail', args=[self.crawl_run.id]),
            reverse('usage_mining:detail', args=[self.crawl_run.id]),
            reverse('text_mining:detail', args=[self.crawl_run.id]),
        ]
        for url in pages_to_check:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, f'href="{guide_url}"')

    def test_existing_named_urls_smoke_status_unchanged(self):
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)
        for name in ('dashboard:index', 'websites:website_input', 'pagerank:index', 'usage_mining:index', 'text_mining:index'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('websites:website_input')).status_code, 200)
        for name in ('dashboard:index', 'pagerank:index', 'usage_mining:index', 'text_mining:index'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_guide_anchor_links_have_matching_ids(self):
        self.client.force_login(self.user)
        urls = [reverse('guide:index')] + [reverse('guide:section', args=[s['slug']]) for s in GUIDE_SECTIONS]
        for url in urls:
            html = self.client.get(url).content.decode('utf-8')
            href_anchors = set(re.findall(r'href="#([^"]+)"', html))
            ids = set(re.findall(r'id="([^"]+)"', html))
            missing = href_anchors - ids
            self.assertEqual(missing, set(), f'Broken #anchors on {url}: {missing}')

    def test_code_map_symbols_exist(self):
        for ref, _ in CODE_MAP_REFS:
            mod_name, sym_name = ref.split(':', 1)
            mod = importlib.import_module(mod_name)
            self.assertTrue(hasattr(mod, sym_name), f'Missing symbol {ref}')

    def test_business_conditions_reflect_live_constants(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('guide:section', args=['business-conditions']))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn(f'1–{MAX_PAGES_LIMIT}', html)
        self.assertIn(f'0–{MAX_DEPTH_LIMIT}', html)
        self.assertIn(str(MAX_RESPONSE_BYTES), html)
        self.assertIn(str(MAX_REDIRECTS), html)
        self.assertIn(str(int(MAX_CRAWL_DELAY_SECONDS)), html)
        self.assertIn(str(MAX_UPLOAD_ROWS), html)
        self.assertIn(str(settings.CRAWL_STALE_MINUTES), html)
        self.assertIn(str(settings.USAGE_MAX_EVENTS), html)
        self.assertIn(f'{SESSION_TIMEOUT_MIN}–{SESSION_TIMEOUT_MAX}m (default {SESSION_TIMEOUT_DEFAULT}m)', html)
        self.assertIn(f'{DAMPING_MIN:.2f}–{DAMPING_MAX:.2f} (default {DAMPING_DEFAULT:.2f})', html)
        self.assertIn(f'{TOP_K_MIN}–{TOP_K_MAX} (default {TOP_K_DEFAULT})', html)
        self.assertIn(f'top {MAX_TOPIC_GROUPS} topic groups', html)
        self.assertGreaterEqual(len(GLOSSARY_TERMS), 30)

    def test_no_external_urls_in_guide_templates(self):
        guide_tpl_dir = Path(settings.BASE_DIR) / 'templates' / 'guide'
        for tpl in guide_tpl_dir.glob('*.html'):
            text = tpl.read_text(encoding='utf-8')
            ext = re.findall(r'(?:src|href)=["\']https?://', text, flags=re.IGNORECASE)
            self.assertEqual(ext, [], f'External URL found in {tpl.name}: {ext}')

    def test_guide_query_count_at_most_three(self):
        self.client.force_login(self.user)
        urls = [reverse('guide:index'), reverse('guide:print_all')] + [
            reverse('guide:section', args=[s['slug']]) for s in GUIDE_SECTIONS
        ]
        for url in urls:
            with CaptureQueriesContext(connection) as ctx:
                resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertLessEqual(len(ctx), 3, f'{url} executed {len(ctx)} queries')

    def test_print_all_includes_every_section_and_requires_login(self):
        print_url = reverse('guide:print_all')
        self.assertEqual(self.client.get(print_url).status_code, 302)

        self.client.force_login(self.user)
        resp = self.client.get(print_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Level 0')
        self.assertContains(resp, 'Level 5')
        self.assertContains(resp, 'Business Conditions')
        self.assertContains(resp, 'Glossary')
        self.assertContains(resp, 'FAQ &amp; Troubleshooting')
        self.assertContains(resp, '10-Minute Demo Script')

    def test_f8_levels_have_self_checks_and_rendered_cdn_allowlist(self):
        from urllib.parse import urlparse

        self.client.force_login(self.user)
        for slug in ('l0-start-here', 'l1-ui-tour', 'l2-modules', 'l3-connections', 'l4-data-adbms', 'l5-engineering'):
            html = self.client.get(reverse('guide:section', args=[slug])).content.decode('utf-8')
            self.assertGreaterEqual(html.count('<details>'), 3, f'{slug} needs >= 3 self-check questions')

        allowed_hosts = {'cdn.jsdelivr.net'}
        urls = [reverse('guide:index'), reverse('guide:print_all')] + [
            reverse('guide:section', args=[s['slug']]) for s in GUIDE_SECTIONS
        ]
        for url in urls:
            html = self.client.get(url).content.decode('utf-8')
            for ext_url in re.findall(r'(?:src|href)=["\'](https?://[^"\']+)["\']', html, flags=re.IGNORECASE):
                self.assertIn(urlparse(ext_url).netloc, allowed_hosts, f'Unexpected CDN host {ext_url} on {url}')
