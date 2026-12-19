from pathlib import Path
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from analysis.models import PageRankResult, TextMiningResult
from crawler_engine.crawler import run_crawl
from crawler_engine.safety import CrawlSafetyError, validate_url_for_mode
from pages.csv_utils import stream_csv_response
from pages.models import WebPage
from usage_mining.models import UsageEvent, UsageSession
from websites.admin import WebsiteAdmin
from websites.models import CrawlRun, Website


class HygieneAndConfigTests(SimpleTestCase):
    def test_t9_requirements_and_lockfile_utf8_and_clean(self):
        base = Path(settings.BASE_DIR)
        req_bytes = (base / 'requirements.txt').read_bytes()
        lock_bytes = (base / 'requirements-lock.txt').read_bytes()

        self.assertNotIn(b'\x00', req_bytes)
        self.assertNotIn(b'\x00', lock_bytes)
        self.assertFalse(lock_bytes.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\r\n', lock_bytes)

        req_text = req_bytes.decode('utf-8')
        lock_text = lock_bytes.decode('utf-8')

        req_pkgs = [
            line.split('==')[0].strip().lower()
            for line in req_text.splitlines()
            if line.strip() and not line.strip().startswith('#')
        ]
        lock_pkgs = {
            line.split('==')[0].strip().lower()
            for line in lock_text.splitlines()
            if line.strip() and not line.strip().startswith('#')
        }
        for pkg in req_pkgs:
            self.assertIn(pkg, lock_pkgs, f'{pkg} missing from requirements-lock.txt')

        forbidden = {'matplotlib', 'plotly', 'openpyxl', 'pymupdf', 'pypdf', 'python-docx', 'xlrd', 'lxml'}
        self.assertTrue(forbidden.isdisjoint(lock_pkgs), f'Forbidden packages in lock: {forbidden & lock_pkgs}')

    def test_t10_no_file_logging_handler_active_during_tests(self):
        import logging

        file_handlers = [
            h for h in logging.getLogger().handlers
            if isinstance(h, logging.FileHandler)
        ]
        self.assertEqual(file_handlers, [])

    def test_t13d_every_settings_env_var_in_env_example(self):
        base = Path(settings.BASE_DIR)
        settings_text = (base / 'config' / 'settings.py').read_text(encoding='utf-8')
        env_example_text = (base / '.env.example').read_text(encoding='utf-8')

        env_vars = set(re.findall(r"os\.getenv\(\s*['\"]([A-Z0-9_]+)['\"]", settings_text))
        defined_keys = {
            line.split('=', 1)[0].strip()
            for line in env_example_text.splitlines()
            if line.strip() and not line.strip().startswith('#') and '=' in line
        }
        missing = env_vars - defined_keys
        self.assertEqual(missing, set(), f'Missing env vars in .env.example: {missing}')

    def test_f5_package_exclude_list(self):
        from scripts.package import is_excluded

        for blocked in [
            Path('.env'),
            Path('.venv/Scripts/python.exe'),
            Path('.git/config'),
            Path('config/__pycache__/settings.cpython-312.pyc'),
            Path('foo.pyc'),
            Path('logs/platform.log'),
            Path('dist/webintelligence.zip'),
            Path('staticfiles/admin/css/base.css'),
            Path('db.sqlite3'),
        ]:
            self.assertTrue(is_excluded(blocked), f'{blocked} should be excluded')

        for allowed in [
            Path('manage.py'),
            Path('.env.example'),
            Path('config/settings.py'),
            Path('templates/base.html'),
        ]:
            self.assertFalse(is_excluded(allowed), f'{allowed} should be included')


class DemoModeGatingTests(TestCase):
    def test_t12_demo_mode_disabled_falls_back_to_public_rules_and_admin_readonly(self):
        self.assertIn('analysis_mode', WebsiteAdmin.readonly_fields)

        with override_settings(ALLOW_DEMO_MODE=False):
            with self.assertRaises(CrawlSafetyError):
                validate_url_for_mode('http://127.0.0.1:8000/demo/', 'demo', check_dns=True)
            with self.assertRaises(CrawlSafetyError):
                validate_url_for_mode('http://localhost:8000/demo/', 'demo', check_dns=False)

            site = Website.objects.create(
                name='Demo Blocked When Disabled',
                start_url='http://127.0.0.1:8000/demo/',
                allowed_host='127.0.0.1',
                analysis_mode='demo',
            )
            run = CrawlRun.objects.create(website=site, max_pages=5, max_depth=1)
            summary = run_crawl(run, fetcher=lambda url: None, delay_seconds=0, check_dns=True)
            self.assertEqual(summary.status, 'failed')
            self.assertEqual(summary.pages_crawled, 0)
            self.assertGreaterEqual(len(summary.errors), 1)


class ExportEndpointsAndStreamCsvTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='csv_tester', password='pass12345')
        self.site = Website.objects.create(
            name='CSV Export Site',
            start_url='https://example.edu/',
            allowed_host='example.edu',
            analysis_mode='public',
        )
        self.run = CrawlRun.objects.create(website=self.site, status='completed', max_pages=10, max_depth=1)
        self.p1 = WebPage.objects.create(
            crawl_run=self.run,
            url='https://example.edu/=home',
            canonical_url='https://example.edu/=home',
            title='=HYPERLINK("http://evil","Click")',
            crawl_depth=0,
            status_code=200,
        )
        self.p2 = WebPage.objects.create(
            crawl_run=self.run,
            url='https://example.edu/+about',
            canonical_url='https://example.edu/+about',
            title='+cmd|calc',
            crawl_depth=1,
            status_code=200,
        )
        self.p3 = WebPage.objects.create(
            crawl_run=self.run,
            url='https://example.edu/@contact',
            canonical_url='https://example.edu/@contact',
            title='@SUM(1,2)',
            crawl_depth=1,
            status_code=200,
        )
        PageRankResult.objects.create(crawl_run=self.run, page=self.p1, pagerank_score=0.5, in_degree=1, out_degree=1)
        TextMiningResult.objects.create(
            page=self.p1,
            keyword='=evil_kw',
            term_frequency=2,
            tfidf_score=0.9,
        )
        now = timezone.now()
        sess = UsageSession.objects.create(
            crawl_run=self.run,
            visitor_pseudonym='+alice',
            start_time=now,
            end_time=now,
            is_synthetic=False,
        )
        UsageEvent.objects.create(session=sess, page=self.p1, page_url=self.p1.canonical_url, timestamp=now)
        UsageEvent.objects.create(session=sess, page=self.p2, page_url=self.p2.canonical_url, timestamp=now)
        UsageEvent.objects.create(session=sess, page=self.p3, page_url=self.p3.canonical_url, timestamp=now)

    def test_f9_stream_csv_response_escapes_formulas(self):
        resp = stream_csv_response(
            'test.csv',
            ['col1', 'col2'],
            [['=1+1', '+2'], ['-3', '@SUM(A1)'], ['\tTAB', '\rCR'], ['safe', None]],
        )
        self.assertTrue(resp.streaming)
        body = b''.join(resp.streaming_content).decode('utf-8')
        lines = [line.strip() for line in body.strip().splitlines()]
        self.assertEqual(lines[0], 'col1,col2')
        self.assertIn("'=1+1,'+2", body)
        self.assertIn("'-3,'@SUM(A1)", body)
        self.assertIn("'\tTAB", body)
        self.assertIn("'\rCR", body)
        self.assertIn('safe,', body)

    def test_f9_export_endpoints_auth_streaming_escape_and_404(self):
        cases = [
            ('text_mining:export_topics_csv', 'url_section,pages,avg_pagerank,total_visits,representative_keywords', "'=evil_kw"),
            ('text_mining:export_keywords_csv', 'page_id,title,canonical_url,keyword,term_frequency,tfidf_score', "'=HYPERLINK"),
            ('usage_mining:export_pages_csv', 'title,page_url,total_visits,unique_sessions', "'=HYPERLINK"),
            ('usage_mining:export_transitions_csv', 'from_title,from_url,to_title,to_url,count', "'=HYPERLINK"),
            ('usage_mining:export_sequences_csv', 'sequence,occurrences', "'=HYPERLINK"),
            ('usage_mining:export_sessions_csv', 'session_id,type,visitor_pseudonym,duration_seconds,page_count,navigation_path', "'+alice"),
        ]
        for url_name, expected_header, expected_escaped in cases:
            url = reverse(url_name, args=[self.run.id])
            self.client.logout()
            anon = self.client.get(url)
            self.assertEqual(anon.status_code, 302, f'{url_name} should require login')

            self.client.force_login(self.user)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'{url_name} failed')
            self.assertTrue(resp.streaming, f'{url_name} must stream')
            body = b''.join(resp.streaming_content).decode('utf-8')
            first_line = body.splitlines()[0].strip()
            self.assertEqual(first_line, expected_header, f'{url_name} header mismatch')
            self.assertIn(expected_escaped, body, f'{url_name} did not escape formula cell')

            missing = self.client.get(reverse(url_name, args=[999999]))
            self.assertEqual(missing.status_code, 404, f'{url_name} should 404 on unknown run')


class DbOptionsTests(SimpleTestCase):
    def test_f11_get_mysql_options_ssl_precedence(self):
        from config.db_options import get_mysql_options

        self.assertEqual(get_mysql_options({}), {})
        self.assertEqual(get_mysql_options({'DB_SSL_REQUIRED': 'False'}), {})
        self.assertEqual(get_mysql_options({'DB_SSL_REQUIRED': 'True'}), {'ssl_mode': 'REQUIRED'})
        self.assertEqual(
            get_mysql_options({'DB_SSL_REQUIRED': 'True', 'DB_SSL_CA': '/etc/ssl/ca.pem'}),
            {'ssl': {'ca': '/etc/ssl/ca.pem'}},
        )
