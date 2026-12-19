from datetime import datetime, timedelta, timezone as dt_timezone
import json

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
import pandas as pd

from crawler_engine.crawler import run_crawl
from tests.test_crawler import _django_client_fetcher
from usage_mining.analyzer import analyze_usage
from usage_mining.models import UsageEvent, UsageSession
from usage_mining.sessionizer import (
    generate_and_sessionize_clickstream,
    sessionize_and_save,
    sessionize_events_dataframe,
)
from websites.models import CrawlRun, Website


class SessionizerUnitTests(TestCase):
    def test_sessionize_splits_on_30_minute_inactivity_gap(self):
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc)
        df = pd.DataFrame([
            {'visitor_pseudonym': 'v1', 'page_url': 'http://testserver/demo/', 'referrer': '', 'timestamp': t0},
            {'visitor_pseudonym': 'v1', 'page_url': 'http://testserver/demo/courses/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=10)},
            {'visitor_pseudonym': 'v1', 'page_url': 'http://testserver/demo/contact/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=55)},
            {'visitor_pseudonym': 'v2', 'page_url': 'http://testserver/demo/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=2)},
            {'visitor_pseudonym': 'v2', 'page_url': 'http://testserver/demo/about/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=7)},
        ])

        result = sessionize_events_dataframe(df, timeout_minutes=30)
        self.assertEqual(result['session_key'].nunique(), 3)
        v1_sessions = result[result['visitor_pseudonym'] == 'v1']['session_seq'].tolist()
        self.assertEqual(v1_sessions, [1, 1, 2])


@override_settings(ROOT_URLCONF='tests.urls_demo')
class UsageMiningIntegrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='usage_tester', password='test-password-123')
        self.demo_site = Website.objects.create(
            name='NorthStar Demo',
            start_url='http://testserver/demo/',
            allowed_host='testserver',
            analysis_mode='demo',
        )
        self.crawl_run = CrawlRun.objects.create(website=self.demo_site, max_pages=50, max_depth=3)
        run_crawl(
            self.crawl_run,
            fetcher=_django_client_fetcher(self.client),
            delay_seconds=0,
            check_dns=False,
        )

    def test_sessionize_and_analyze_exact_metrics(self):
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc)
        raw_events = [
            {'visitor_pseudonym': 'u1', 'page_url': 'http://testserver/demo/', 'referrer': '', 'timestamp': t0},
            {'visitor_pseudonym': 'u1', 'page_url': 'http://testserver/demo/courses/', 'referrer': 'http://testserver/demo/', 'timestamp': t0 + timedelta(minutes=5)},
            # 45-minute gap -> new session (bounce)
            {'visitor_pseudonym': 'u1', 'page_url': 'http://testserver/demo/contact/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=50)},
            {'visitor_pseudonym': 'u2', 'page_url': 'http://testserver/demo/', 'referrer': '', 'timestamp': t0 + timedelta(minutes=1)},
            {'visitor_pseudonym': 'u2', 'page_url': 'http://testserver/demo/courses/', 'referrer': 'http://testserver/demo/', 'timestamp': t0 + timedelta(minutes=4)},
        ]

        summary = sessionize_and_save(self.crawl_run, raw_events, timeout_minutes=30)
        self.assertEqual(summary.sessions_created, 3)
        self.assertEqual(summary.events_ingested, 5)

        report = analyze_usage(self.crawl_run)
        self.assertEqual(report.total_sessions, 3)
        self.assertEqual(report.total_visits, 5)
        self.assertEqual(report.unique_visitors, 2)
        self.assertAlmostEqual(report.bounce_rate, 33.3, places=1)
        self.assertEqual(report.top_transitions[0]['from_url'], 'http://testserver/demo/')
        self.assertEqual(report.top_transitions[0]['to_url'], 'http://testserver/demo/courses/')
        self.assertEqual(report.top_transitions[0]['count'], 2)

    def test_synthetic_clickstream_and_usage_views(self):
        summary = generate_and_sessionize_clickstream(self.crawl_run, num_visitors=15, seed=7)
        self.assertGreaterEqual(summary.sessions_created, 15)
        self.assertGreater(summary.events_ingested, 15)
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run).count(), summary.sessions_created)
        self.assertFalse(
            UsageEvent.objects.filter(session__crawl_run=self.crawl_run, page__isnull=True).exists()
        )

        self.client.force_login(self.user)
        post_resp = self.client.post(
            reverse('usage_mining:generate', args=[self.crawl_run.id]),
            {'num_visitors': '12', 'timeout_minutes': '30'},
        )
        self.assertEqual(post_resp.status_code, 302)

        detail_resp = self.client.get(reverse('usage_mining:detail', args=[self.crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Most Visited Pages')
        self.assertContains(detail_resp, 'Top Navigation Transitions')

    def test_csv_log_upload_creates_real_sessions(self):
        self.client.force_login(self.user)
        csv_content = (
            "visitor_pseudonym,page_url,referrer,timestamp\n"
            "real_u1,/demo/,,2026-12-06T10:00:00Z\n"
            "real_u1,/demo/courses/,/demo/,2026-12-06T10:03:00Z\n"
            "real_u1,/demo/contact/,,2026-12-06T10:50:00Z\n"
        ).encode('utf-8')
        upload_file = SimpleUploadedFile('real_logs.csv', csv_content, content_type='text/csv')
        upload_resp = self.client.post(
            reverse('usage_mining:upload', args=[self.crawl_run.id]),
            {'log_file': upload_file, 'timeout_minutes': '30'},
        )
        self.assertEqual(upload_resp.status_code, 302)
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=False).count(), 2)
        self.assertEqual(UsageEvent.objects.filter(session__crawl_run=self.crawl_run).count(), 3)
        # Relative paths in CSV must resolve to crawled WebPage foreign keys.
        self.assertFalse(
            UsageEvent.objects.filter(session__crawl_run=self.crawl_run, page__isnull=True).exists()
        )

        # Running synthetic simulation afterward must NOT delete real sessions.
        gen_resp = self.client.post(
            reverse('usage_mining:generate', args=[self.crawl_run.id]),
            {'num_visitors': '8', 'timeout_minutes': '30'},
        )
        self.assertEqual(gen_resp.status_code, 302)
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=False).count(), 2)
        self.assertGreaterEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=True).count(), 8)

    def test_usage_analyzer_respects_event_cap_and_sets_is_capped(self):
        from django.test import override_settings

        generate_and_sessionize_clickstream(self.crawl_run, num_visitors=10, seed=11)
        with override_settings(USAGE_MAX_EVENTS=3):
            report = analyze_usage(self.crawl_run)
        self.assertTrue(report.is_capped)
        self.assertGreater(report.total_visits, 3)
        self.assertGreaterEqual(report.total_sessions, 10)
        self.assertLessEqual(report.bounce_rate, 100.0)
