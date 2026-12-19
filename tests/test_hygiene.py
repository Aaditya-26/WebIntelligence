from pathlib import Path
import re

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from crawler_engine.crawler import run_crawl
from crawler_engine.safety import CrawlSafetyError, validate_url_for_mode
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
