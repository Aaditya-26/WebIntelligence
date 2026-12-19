from types import SimpleNamespace
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
import requests

from crawler_engine.crawler import run_crawl
from crawler_engine.parser import parse_html
from crawler_engine.robots import DEFAULT_USER_AGENT, RobotsChecker
from crawler_engine.safety import CrawlSafetyError, clamp_crawl_limits, validate_url_for_mode
from crawler_engine.url_utils import normalize_url
from pages.models import PageLink, WebPage
from websites.models import CrawlRun, Website


def _django_client_fetcher(client: Client):
    """Adapt Django's test Client to the requests-like fetcher interface used by WebCrawler."""
    def _fetch(url: str):
        parsed = urlparse(url)
        path = parsed.path or '/'
        if parsed.query:
            path = f"{path}?{parsed.query}"
        resp = client.get(
            path,
            HTTP_HOST=parsed.netloc or 'testserver',
            HTTP_USER_AGENT=DEFAULT_USER_AGENT,
            follow=True,
        )
        final_path = resp.redirect_chain[-1][0] if getattr(resp, 'redirect_chain', None) else path
        final_url = final_path if final_path.startswith('http') else f"http://{parsed.netloc or 'testserver'}{final_path}"
        return SimpleNamespace(
            status_code=resp.status_code,
            url=final_url,
            text=resp.content.decode('utf-8', errors='replace'),
            headers={'Content-Type': resp.get('Content-Type', 'text/html')},
        )
    return _fetch


class UrlUtilsAndSafetyTests(TestCase):
    def test_normalize_url_canonicalization(self):
        self.assertEqual(
            normalize_url('/courses/mca/?utm_source=test&b=2&a=1#section', base_url='https://Example.COM:443/'),
            'https://example.com/courses/mca/?a=1&b=2',
        )
        self.assertIsNone(normalize_url('mailto:info@example.com'))
        self.assertIsNone(normalize_url('javascript:void(0)'))
        self.assertIsNone(normalize_url('#top'))

    def test_public_mode_blocks_private_and_localhost(self):
        for bad_url in (
            'http://localhost:8000/',
            'http://127.0.0.1:8000/demo/',
            'http://10.0.0.5/',
            'http://192.168.1.10/admin',
        ):
            with self.assertRaises(CrawlSafetyError):
                validate_url_for_mode(bad_url, 'public', check_dns=True)

    def test_demo_mode_scopes_to_demo_prefix(self):
        self.assertEqual(
            validate_url_for_mode('http://127.0.0.1:8000/demo/', 'demo'),
            'http://127.0.0.1:8000/demo/',
        )
        with self.assertRaises(CrawlSafetyError):
            validate_url_for_mode('http://127.0.0.1:8000/admin/', 'demo')
        with self.assertRaises(CrawlSafetyError):
            validate_url_for_mode('https://example.com/demo/', 'demo')

    def test_clamp_crawl_limits(self):
        self.assertEqual(clamp_crawl_limits(500, 10), (100, 3))
        self.assertEqual(clamp_crawl_limits(0, -1), (1, 0))


@override_settings(ROOT_URLCONF='tests.urls_demo')
class ParserAndRobotsTests(TestCase):
    def test_parse_html_strips_scripts_and_deduplicates_links(self):
        html = """
        <html>
          <head><title>  Test   Page </title><script>var secret = 1;</script></head>
          <body>
            <style>.hidden { display: none; }</style>
            <h1>Welcome</h1>
            <p>ADBMS and Web Mining</p>
            <a href="/about#team">About Us</a>
            <a href="/about">Duplicate About</a>
            <a href="mailto:test@example.com">Email</a>
          </body>
        </html>
        """
        parsed = parse_html(html, 'https://example.com/')
        self.assertEqual(parsed.title, 'Test Page')
        self.assertIn('Welcome ADBMS and Web Mining', parsed.content)
        self.assertNotIn('secret', parsed.content)
        self.assertEqual(parsed.links, [('https://example.com/about', 'About Us')])

    def test_parse_html_preserves_article_header_and_strips_site_boilerplate(self):
        html = """
        <html><body>
            <header>SiteBannerText</header>
            <nav><a href="/nav-target">NavText</a></nav>
            <aside>SidebarNoiseOutsideMain</aside>
            <main>
                <article>
                    <header><h1>Article Headline Kept</h1></header>
                    <p>Main article body.</p>
                </article>
            </main>
            <footer>SiteFooterNoise</footer>
        </body></html>
        """
        parsed = parse_html(html, 'https://example.com/')
        self.assertIn('Article Headline Kept', parsed.content)
        self.assertIn('Main article body.', parsed.content)
        self.assertNotIn('SiteBannerText', parsed.content)
        self.assertNotIn('NavText', parsed.content)
        self.assertNotIn('SidebarNoiseOutsideMain', parsed.content)
        self.assertNotIn('SiteFooterNoise', parsed.content)
        self.assertEqual([u for u, _ in parsed.links], ['https://example.com/nav-target'])

    def test_robots_checker_respects_demo_disallow(self):
        checker = RobotsChecker(fetcher=_django_client_fetcher(self.client), analysis_mode='demo')
        self.assertTrue(checker.can_fetch('http://testserver/demo/'))
        self.assertFalse(checker.can_fetch('http://testserver/demo/private/'))

    def test_robots_checker_rfc9309_status_codes_and_crawl_delay(self):
        # 5xx -> disallow all and record error
        c500 = RobotsChecker(fetcher=lambda u: SimpleNamespace(status_code=503, text=''))
        self.assertFalse(c500.can_fetch('https://example.com/'))
        self.assertTrue(any('503' in err for err in c500.errors))

        # Network exception -> disallow all and record error
        def boom(_url):
            raise requests.Timeout('robots timeout')

        c_err = RobotsChecker(fetcher=boom)
        self.assertFalse(c_err.can_fetch('https://example.com/'))
        self.assertTrue(any('fetch error' in err for err in c_err.errors))

        # 404 -> allow all
        c404 = RobotsChecker(fetcher=lambda u: SimpleNamespace(status_code=404, text=''))
        self.assertTrue(c404.can_fetch('https://example.com/'))

        # 401/403 -> disallow all
        c403 = RobotsChecker(fetcher=lambda u: SimpleNamespace(status_code=403, text=''))
        self.assertFalse(c403.can_fetch('https://example.com/'))

        # Crawl-delay honoured and capped at 10s
        c_delay = RobotsChecker(
            fetcher=lambda u: SimpleNamespace(
                status_code=200,
                text='User-agent: *\nCrawl-delay: 25\nAllow: /\n',
            )
        )
        self.assertTrue(c_delay.can_fetch('https://example.com/'))
        self.assertEqual(c_delay.get_crawl_delay('https://example.com/'), 10.0)


@override_settings(ROOT_URLCONF='tests.urls_demo')
class DemoCrawlIntegrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tester', password='test-password-123')
        self.demo_site = Website.objects.create(
            name='NorthStar Demo',
            start_url='http://testserver/demo/',
            allowed_host='testserver',
            analysis_mode='demo',
        )

    def test_full_demo_bfs_crawl_discovers_all_12_pages_with_expected_depths(self):
        crawl_run = CrawlRun.objects.create(website=self.demo_site, max_pages=50, max_depth=3)
        summary = run_crawl(
            crawl_run,
            fetcher=_django_client_fetcher(self.client),
            delay_seconds=0,
            check_dns=False,
        )

        self.assertEqual(summary.status, 'completed')
        self.assertEqual(summary.pages_crawled, 12)
        crawl_run.refresh_from_db()
        self.assertEqual(crawl_run.status, 'completed')
        self.assertEqual(crawl_run.pages_crawled, 12)

        depths = {
            page.canonical_url.replace('http://testserver', ''): page.crawl_depth
            for page in WebPage.objects.filter(crawl_run=crawl_run)
        }
        self.assertEqual(depths['/demo/'], 0)
        self.assertEqual(depths['/demo/courses/'], 1)
        self.assertEqual(depths['/demo/courses/mca/'], 2)
        self.assertEqual(depths['/demo/courses/bca/'], 2)
        self.assertEqual(depths['/demo/library/'], 2)

        internal_links = PageLink.objects.filter(source_page__crawl_run=crawl_run, is_internal=True)
        self.assertTrue(internal_links.exists())
        self.assertFalse(internal_links.filter(target_page__isnull=True).exists())

    def test_depth_and_page_limits_are_enforced(self):
        depth_1_run = CrawlRun.objects.create(website=self.demo_site, max_pages=50, max_depth=1)
        summary_d1 = run_crawl(
            depth_1_run,
            fetcher=_django_client_fetcher(self.client),
            delay_seconds=0,
            check_dns=False,
        )
        # Home (depth 0) + 8 pages linked from Home (depth 1) = 9 pages.
        self.assertEqual(summary_d1.pages_crawled, 9)

        limited_run = CrawlRun.objects.create(website=self.demo_site, max_pages=5, max_depth=3)
        summary_p5 = run_crawl(
            limited_run,
            fetcher=_django_client_fetcher(self.client),
            delay_seconds=0,
            check_dns=False,
        )
        self.assertEqual(summary_p5.pages_crawled, 5)

    def test_duplicate_url_constraint_prevents_duplicates_in_same_crawl(self):
        crawl_run = CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1)
        WebPage.objects.create(
            crawl_run=crawl_run,
            url='http://testserver/demo/',
            canonical_url='http://testserver/demo/',
            title='Home',
            crawl_depth=0,
            status_code=200,
        )
        with self.assertRaises(IntegrityError):
            WebPage.objects.create(
                crawl_run=crawl_run,
                url='http://testserver/demo/',
                canonical_url='http://testserver/demo/',
                title='Home Duplicate',
                crawl_depth=0,
                status_code=200,
            )

    def test_crawler_handles_http_errors_and_timeouts_gracefully(self):
        public_site = Website.objects.create(
            name='Mock Public Site',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        crawl_run = CrawlRun.objects.create(website=public_site, max_pages=10, max_depth=2)

        def fake_fetcher(url):
            if url == 'https://example.edu/robots.txt':
                return SimpleNamespace(status_code=404, text='', url=url, headers={})
            if url == 'https://example.edu/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text=(
                        '<html><head><title>Root</title></head><body>'
                        '<a href="/missing">404</a>'
                        '<a href="/timeout">Timeout</a>'
                        '<a href="https://external.org/out">External</a>'
                        '</body></html>'
                    ),
                )
            if url == 'https://example.edu/missing':
                return SimpleNamespace(status_code=404, url=url, headers={'Content-Type': 'text/html'}, text='')
            if url == 'https://example.edu/timeout':
                raise requests.Timeout('Read timed out')
            raise AssertionError(f"Unexpected external fetch: {url}")

        summary = run_crawl(crawl_run, fetcher=fake_fetcher, delay_seconds=0, check_dns=False)
        self.assertEqual(summary.status, 'completed')
        self.assertEqual(summary.pages_crawled, 1)
        self.assertEqual(len(summary.errors), 2)
        self.assertEqual(PageLink.objects.filter(source_page__crawl_run=crawl_run, is_internal=False).count(), 1)

    def test_crawler_blocks_ssrf_redirect_before_fetching_target(self):
        public_site = Website.objects.create(
            name='Redirect Trap',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        crawl_run = CrawlRun.objects.create(website=public_site, max_pages=10, max_depth=1)
        fetched_urls = []

        def fake_fetcher(url):
            fetched_urls.append(url)
            if url == 'https://example.edu/robots.txt':
                return SimpleNamespace(status_code=404, text='', url=url, headers={})
            if url == 'https://example.edu/':
                return SimpleNamespace(
                    status_code=302,
                    url=url,
                    headers={'Location': 'http://127.0.0.1/internal-secret'},
                    text='',
                )
            raise AssertionError(f"Blocked redirect target must never be fetched: {url}")

        summary = run_crawl(crawl_run, fetcher=fake_fetcher, delay_seconds=0, check_dns=False)
        self.assertEqual(summary.status, 'failed')
        self.assertEqual(summary.pages_crawled, 0)
        self.assertNotIn('http://127.0.0.1/internal-secret', fetched_urls)
        self.assertTrue(any('blocked' in err for err in summary.errors))
        crawl_run.refresh_from_db()
        self.assertIn('blocked', crawl_run.error_summary)

    def test_redirected_page_preserves_incoming_links_and_www_apex_alias(self):
        public_site = Website.objects.create(
            name='Apex Redirect Site',
            start_url='https://ex.test/',
            allowed_host='ex.test',
            analysis_mode='public',
        )
        crawl_run = CrawlRun.objects.create(website=public_site, max_pages=10, max_depth=2)

        def fake_fetcher(url):
            if url in ('https://ex.test/robots.txt', 'https://www.ex.test/robots.txt'):
                return SimpleNamespace(status_code=404, text='', url=url, headers={})
            if url == 'https://ex.test/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text=(
                        '<html><head><title>Home</title></head><body>'
                        '<a href="/contact">Contact</a>'
                        '<a href="https://www.ex.test/about">About</a>'
                        '</body></html>'
                    ),
                )
            if url == 'https://ex.test/contact':
                return SimpleNamespace(
                    status_code=301,
                    url=url,
                    headers={'Location': 'https://ex.test/contact/'},
                    text='',
                )
            if url == 'https://ex.test/contact/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>Contact</title></head><body><a href="/contact">Self</a></body></html>',
                )
            if url == 'https://www.ex.test/about':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>About</title></head><body><a href="/contact">Contact Us</a></body></html>',
                )
            raise AssertionError(f"Unexpected fetch: {url}")

        summary = run_crawl(crawl_run, fetcher=fake_fetcher, delay_seconds=0, check_dns=False)
        self.assertEqual(summary.status, 'completed')
        self.assertEqual(summary.pages_crawled, 3)

        contact_page = WebPage.objects.get(crawl_run=crawl_run, canonical_url='https://ex.test/contact/')
        contact_links = PageLink.objects.filter(source_page__crawl_run=crawl_run, target_url='https://ex.test/contact')
        self.assertGreaterEqual(contact_links.count(), 2)
        self.assertFalse(contact_links.filter(target_page__isnull=True).exists())
        self.assertTrue(all(link.target_page_id == contact_page.id for link in contact_links))

    def test_website_views_require_auth_and_render_cleanly(self):
        anon_resp = self.client.get(reverse('websites:website_input'))
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn('/accounts/login/', anon_resp['Location'])

        self.client.force_login(self.user)
        resp = self.client.get(reverse('websites:website_input'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'NorthStar Demo')
        self.assertNotContains(resp, 'Launch Demo Crawl')

        crawl_run = CrawlRun.objects.create(website=self.demo_site, max_pages=50, max_depth=3)
        run_crawl(crawl_run, fetcher=_django_client_fetcher(self.client), delay_seconds=0, check_dns=False)

        detail_resp = self.client.get(reverse('websites:crawl_results', args=[crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Master of Computer Applications (MCA)')
        self.assertEqual(len(detail_resp.context['pages']), 10)
        self.assertEqual(len(detail_resp.context['links']), 10)

        detail_p2 = self.client.get(
            f"{reverse('websites:crawl_results', args=[crawl_run.id])}?pages_page=2&links_size=30"
        )
        self.assertEqual(detail_p2.status_code, 200)
        self.assertEqual(len(detail_p2.context['pages']), 2)
        self.assertEqual(len(detail_p2.context['links']), 30)

    def test_www_apex_dedupe_and_skip_query_traps_keeps_search_root(self):
        site = Website.objects.create(
            name='Trap & WWW Test',
            start_url='https://ex.test/',
            allowed_host='ex.test',
            analysis_mode='public',
        )
        crawl_run = CrawlRun.objects.create(website=site, max_pages=20, max_depth=2)

        def fake_fetcher(url):
            if url in ('https://ex.test/robots.txt', 'https://www.ex.test/robots.txt'):
                return SimpleNamespace(status_code=404, text='', url=url, headers={})
            if url == 'https://ex.test/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text=(
                        '<html><head><title>Home</title></head><body>'
                        '<a href="https://ex.test/about">About Apex</a>'
                        '<a href="https://www.ex.test/about">About WWW</a>'
                        '<a href="https://ex.test/search/">Search Root</a>'
                        '<a href="https://ex.test/search/?t=math">Search Trap</a>'
                        '</body></html>'
                    ),
                )
            if url in ('https://ex.test/about', 'https://www.ex.test/about'):
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>About</title></head><body>About page</body></html>',
                )
            if url == 'https://ex.test/search/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>Search</title></head><body>Search root</body></html>',
                )
            raise AssertionError(f"Should not fetch query trap URL: {url}")

        summary = run_crawl(crawl_run, fetcher=fake_fetcher, delay_seconds=0, check_dns=False, skip_query_urls=True)
        self.assertEqual(summary.status, 'completed')
        # Home + About (deduped across ex.test and www.ex.test) + /search/ = 3 pages
        self.assertEqual(summary.pages_crawled, 3)
        self.assertTrue(WebPage.objects.filter(crawl_run=crawl_run, canonical_url='https://ex.test/search/').exists())

    def test_skip_query_urls_persists_from_form_and_crawler_honours_stored_value(self):
        from websites.forms import CrawlRunForm

        form_on = CrawlRunForm(data={'max_pages': 10, 'max_depth': 1, 'skip_query_urls': True})
        self.assertTrue(form_on.is_valid())
        run_on = form_on.save(commit=False)
        run_on.website = self.demo_site
        run_on.save()
        self.assertTrue(run_on.skip_query_urls)

        form_off = CrawlRunForm(data={'max_pages': 10, 'max_depth': 1, 'skip_query_urls': False})
        self.assertTrue(form_off.is_valid())
        run_off = form_off.save(commit=False)
        run_off.website = self.demo_site
        run_off.save()
        self.assertFalse(run_off.skip_query_urls)

        # Crawler honours stored CrawlRun.skip_query_urls=False when not overridden.
        site = Website.objects.create(
            name='Stored Flag Site',
            start_url='https://flag.test/',
            allowed_host='flag.test',
            analysis_mode='public',
        )
        stored_off_run = CrawlRun.objects.create(website=site, max_pages=10, max_depth=1, skip_query_urls=False)

        def fake_fetcher(url):
            if url == 'https://flag.test/robots.txt':
                return SimpleNamespace(status_code=404, text='', url=url, headers={})
            if url == 'https://flag.test/':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>Home</title></head><body><a href="/items?p=2">Page 2</a></body></html>',
                )
            if url == 'https://flag.test/items?p=2':
                return SimpleNamespace(
                    status_code=200,
                    url=url,
                    headers={'Content-Type': 'text/html'},
                    text='<html><head><title>Page 2</title></head><body>Query page</body></html>',
                )
            raise AssertionError(f"Unexpected URL: {url}")

        summary = run_crawl(stored_off_run, fetcher=fake_fetcher, delay_seconds=0, check_dns=False)
        self.assertEqual(summary.pages_crawled, 2)

    def test_mark_stale_crawls_command_and_atomic_guard(self):
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone

        stale_run = CrawlRun.objects.create(
            website=self.demo_site,
            max_pages=10,
            max_depth=1,
            status='running',
            started_at=timezone.now() - timedelta(minutes=45),
        )
        call_command('mark_stale_crawls')
        stale_run.refresh_from_db()
        self.assertEqual(stale_run.status, 'failed')
        self.assertIn('runtime limit', stale_run.error_summary)

        # Fallback to created_at when started_at is None
        stale_no_start = CrawlRun.objects.create(
            website=self.demo_site,
            max_pages=10,
            max_depth=1,
            status='running',
        )
        CrawlRun.objects.filter(pk=stale_no_start.pk).update(
            created_at=timezone.now() - timedelta(minutes=45)
        )
        call_command('mark_stale_crawls')
        stale_no_start.refresh_from_db()
        self.assertEqual(stale_no_start.status, 'failed')

    def test_edit_website_refuses_host_change_with_existing_runs_and_blocks_ssrf(self):
        from tests.helpers import patch_public_dns

        self.client.force_login(self.user)
        CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1, status='completed')

        with patch_public_dns():
            resp = self.client.post(
                reverse('websites:edit_website', args=[self.demo_site.id]),
                {'name': 'Changed Host', 'start_url': 'https://another-domain.org/'},
            )
        self.assertEqual(resp.status_code, 302)
        self.demo_site.refresh_from_db()
        self.assertEqual(self.demo_site.allowed_host, 'testserver')

        # Private/loopback SSRF URL is also rejected.
        ssrf_resp = self.client.post(
            reverse('websites:edit_website', args=[self.demo_site.id]),
            {'name': 'SSRF', 'start_url': 'http://127.0.0.1:8000/secret/'},
        )
        self.assertEqual(ssrf_resp.status_code, 302)
        self.demo_site.refresh_from_db()
        self.assertNotEqual(self.demo_site.name, 'SSRF')

    def test_pagelink_crawl_run_autofill_and_backfill_function(self):
        from django.apps import apps
        from django.db import connection
        import importlib

        if connection.vendor != 'mysql':
            self.skipTest('MySQL-only backfill function test')

        mig = importlib.import_module('pages.migrations.0002_pagelink_crawl_run')
        crawl_run = CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1)
        page = WebPage.objects.create(
            crawl_run=crawl_run,
            url='http://testserver/demo/p1',
            canonical_url='http://testserver/demo/p1',
            title='P1',
            crawl_depth=0,
            status_code=200,
        )
        # PageLink.save() fills crawl_run automatically from source_page
        link = PageLink.objects.create(
            source_page=page,
            target_url='https://example.com/',
            is_internal=False,
        )
        self.assertEqual(link.crawl_run_id, crawl_run.id)

        # Verify backfill function works cleanly on existing rows
        with connection.schema_editor() as editor:
            mig.backfill_pagelink_crawl_run(apps, editor)

    def test_edit_website_and_duplicate_running_crawl_guard(self):
        from tests.helpers import patch_public_dns

        self.client.force_login(self.user)
        with patch_public_dns():
            edit_resp = self.client.post(
                reverse('websites:edit_website', args=[self.demo_site.id]),
                {'name': 'NorthStar Renamed', 'start_url': 'https://example.org/'},
            )
        self.assertEqual(edit_resp.status_code, 302)
        self.demo_site.refresh_from_db()
        self.assertEqual(self.demo_site.name, 'NorthStar Renamed')
        self.assertEqual(self.demo_site.allowed_host, 'example.org')

        CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1, status='running')
        dup_resp = self.client.post(
            reverse('websites:start_crawl', args=[self.demo_site.id]),
            {'max_pages': '10', 'max_depth': '1'},
        )
        self.assertEqual(dup_resp.status_code, 302)
        self.assertEqual(CrawlRun.objects.filter(website=self.demo_site, status='running').count(), 1)

    def test_crawl_status_endpoint_and_background_thread_mode(self):
        from unittest.mock import patch
        from django.test import override_settings

        run = CrawlRun.objects.create(
            website=self.demo_site,
            max_pages=25,
            max_depth=2,
            status='running',
            pages_crawled=7,
        )
        self.client.force_login(self.user)
        status_resp = self.client.get(reverse('websites:crawl_status', args=[run.id]))
        self.assertEqual(status_resp.status_code, 200)
        payload = status_resp.json()
        self.assertEqual(payload['status'], 'running')
        self.assertEqual(payload['pages_crawled'], 7)
        self.assertEqual(payload['max_pages'], 25)

        results_resp = self.client.get(reverse('websites:crawl_results', args=[run.id]))
        self.assertEqual(results_resp.status_code, 200)
        self.assertContains(results_resp, 'crawlProgressBar')

        run.status = 'completed'
        run.save(update_fields=['status'])

        with override_settings(CRAWL_SYNC=False), \
             patch('websites.views.threading.Thread') as mock_thread:
            start_resp = self.client.post(
                reverse('websites:start_crawl', args=[self.demo_site.id]),
                {'max_pages': '10', 'max_depth': '1'},
            )
            self.assertEqual(start_resp.status_code, 302)
            mock_thread.assert_called_once()
            mock_thread.return_value.start.assert_called_once()

    def test_f2_pending_guard_stale_pending_and_semaphore_concurrency(self):
        import threading
        import time
        from datetime import timedelta
        from unittest.mock import patch
        from django.test import override_settings
        from django.utils import timezone
        from websites.services import mark_stale_crawl_runs

        self.client.force_login(self.user)

        # 1. Pending run blocks a second start on the same website
        pending_run = CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1, status='pending')
        dup_resp = self.client.post(
            reverse('websites:start_crawl', args=[self.demo_site.id]),
            {'max_pages': '10', 'max_depth': '1'},
        )
        self.assertEqual(dup_resp.status_code, 302)
        self.assertEqual(CrawlRun.objects.filter(website=self.demo_site, status='pending').count(), 1)

        # Status JSON reports queued for pending runs
        q_resp = self.client.get(reverse('websites:crawl_status', args=[pending_run.id]))
        self.assertTrue(q_resp.json()['queued'])
        self.assertEqual(q_resp.json()['status_label'], 'Queued')

        # 2. Stale pending (> 5 min) becomes failed
        CrawlRun.objects.filter(pk=pending_run.pk).update(created_at=timezone.now() - timedelta(minutes=6))
        self.assertEqual(mark_stale_crawl_runs(website=self.demo_site), 1)
        pending_run.refresh_from_db()
        self.assertEqual(pending_run.status, 'failed')


class CrawlConcurrencyTransactionTests(TransactionTestCase):
    def test_f2_two_queued_runs_with_limit_one_never_overlap(self):
        import threading
        import time
        from unittest.mock import patch

        user = get_user_model().objects.create_user(username='conc_user', password='pass12345')
        site1 = Website.objects.create(
            name='Conc Site 1',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        site2 = Website.objects.create(
            name='Conc Site 2',
            start_url='https://example.org/',
            allowed_host='example.org',
            analysis_mode='public',
        )
        self.client.force_login(user)

        active = 0
        max_active = 0
        lock = threading.Lock()
        threads = []
        real_thread = threading.Thread

        def fake_crawl(cr, **kwargs):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            cr.status = 'completed'
            cr.save(update_fields=['status'])
            return type('S', (), {'status': 'completed', 'pages_crawled': 0, 'links_recorded': 0, 'errors': []})()

        def capture_thread(*args, **kwargs):
            t = real_thread(*args, **kwargs)
            threads.append(t)
            return t

        with override_settings(CRAWL_SYNC=False, CRAWL_MAX_CONCURRENT=1), \
             patch('websites.views.run_crawl', side_effect=fake_crawl), \
             patch('websites.views.threading.Thread', side_effect=capture_thread):
            self.client.post(reverse('websites:start_crawl', args=[site1.id]), {'max_pages': '5', 'max_depth': '1'})
            self.client.post(reverse('websites:start_crawl', args=[site2.id]), {'max_pages': '5', 'max_depth': '1'})
            for t in threads:
                t.join(timeout=5)
        self.assertEqual(max_active, 1)

    def test_f3_robots_503_zero_pages_marks_failed_and_analytics_errors_persisted(self):
        from unittest.mock import patch

        site = Website.objects.create(
            name='Robots 503 Site',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        run = CrawlRun.objects.create(website=site, max_pages=5, max_depth=1)

        def fetcher_503(url):
            return SimpleNamespace(status_code=503, url=url, headers={}, text='')

        summary = run_crawl(run, fetcher=fetcher_503, delay_seconds=0, check_dns=False)
        self.assertEqual(summary.status, 'failed')
        self.assertEqual(summary.pages_crawled, 0)
        run.refresh_from_db()
        self.assertEqual(run.status, 'failed')
        self.assertTrue(run.error_summary)

        user = get_user_model().objects.create_user(username='f3_user', password='pass12345')
        self.client.force_login(user)
        with patch('websites.views.run_crawl', side_effect=lambda cr, **kw: (CrawlRun.objects.filter(pk=cr.pk).update(status='completed', pages_crawled=1), type('S', (), {'status': 'completed', 'pages_crawled': 1, 'links_recorded': 0, 'errors': []})())[1]), \
             patch('websites.views.calculate_and_save_pagerank', side_effect=RuntimeError('pr oops')), \
             patch('websites.views.analyze_and_save_text_mining', side_effect=RuntimeError('tm oops')):
            self.client.post(reverse('websites:start_crawl', args=[site.id]), {'max_pages': '5', 'max_depth': '1'})

        latest = CrawlRun.objects.filter(website=site).order_by('-id').first()
        self.assertEqual(latest.status, 'completed')
        self.assertIn('PageRank failed: pr oops', latest.error_summary)
        self.assertIn('Text Mining failed: tm oops', latest.error_summary)
