from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
import requests

from analysis.models import PageRankResult, TextMiningResult
from crawler_engine.crawler import run_crawl
from pagerank.algorithm import calculate_and_save_pagerank
from pages.models import WebPage
from text_mining.analyzer import analyze_and_save_text_mining
from usage_mining.models import UsageSession
from usage_mining.sessionizer import generate_and_sessionize_clickstream
from websites.models import CrawlRun, Website


@override_settings(ROOT_URLCONF='tests.urls_demo')
class LiveHttpPipelineTests(LiveServerTestCase):
    """End-to-end test exercising real HTTP requests against the demo website."""

    def test_real_http_crawl_and_full_mining_pipeline(self):
        start_url = f"{self.live_server_url}/demo/"
        hostname = urlparse(start_url).hostname

        website = Website.objects.create(
            name='Live Demo Site',
            start_url=start_url,
            allowed_host=hostname,
            analysis_mode='demo',
        )
        crawl_run = CrawlRun.objects.create(website=website, max_pages=50, max_depth=3)

        crawl_summary = run_crawl(crawl_run, delay_seconds=0)
        self.assertEqual(crawl_summary.status, 'completed')
        self.assertEqual(crawl_summary.pages_crawled, 12)
        self.assertEqual(WebPage.objects.filter(crawl_run=crawl_run).count(), 12)

        pr_summary = calculate_and_save_pagerank(crawl_run, damping=0.85)
        self.assertEqual(pr_summary.results_saved, 12)
        self.assertEqual(PageRankResult.objects.filter(crawl_run=crawl_run).count(), 12)

        usage_summary = generate_and_sessionize_clickstream(crawl_run, num_visitors=15, timeout_minutes=30)
        self.assertGreaterEqual(usage_summary.sessions_created, 15)
        self.assertEqual(UsageSession.objects.filter(crawl_run=crawl_run).count(), usage_summary.sessions_created)

        text_summary = analyze_and_save_text_mining(crawl_run, top_k_per_page=10)
        self.assertEqual(text_summary.pages_analyzed, 12)
        self.assertGreater(TextMiningResult.objects.filter(page__crawl_run=crawl_run).count(), 50)

        User = get_user_model()
        User.objects.create_user(username='e2e_admin', password='e2e-password-123')

        session = requests.Session()
        # Unauthenticated dashboard access should redirect to login.
        anon_resp = session.get(f"{self.live_server_url}/dashboard/{crawl_run.id}/", allow_redirects=False, timeout=10)
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn('/accounts/login/', anon_resp.headers.get('Location', ''))

        login_page = session.get(f"{self.live_server_url}/accounts/login/", timeout=10)
        self.assertEqual(login_page.status_code, 200)
        csrf_token = session.cookies.get('csrftoken', '')
        login_resp = session.post(
            f"{self.live_server_url}/accounts/login/",
            data={'username': 'e2e_admin', 'password': 'e2e-password-123', 'csrfmiddlewaretoken': csrf_token},
            headers={'Referer': f"{self.live_server_url}/accounts/login/"},
            timeout=10,
        )
        self.assertEqual(login_resp.status_code, 200)

        resp = session.get(f"{self.live_server_url}/dashboard/{crawl_run.id}/", timeout=10)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('Web Intelligence Analytics Dashboard', resp.text)
        self.assertIn('ADBMS SQL Relational Reports', resp.text)
        self.assertIn('Most-Linked Pages', resp.text)
