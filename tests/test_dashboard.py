from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from analysis.models import PageRankResult, TextMiningResult
from crawler_engine.crawler import run_crawl
from dashboard.reports import get_adbms_sql_reports
from pages.models import WebPage
from tests.test_crawler import _django_client_fetcher
from usage_mining.models import UsageEvent, UsageSession
from websites.models import CrawlRun, Website


@override_settings(ROOT_URLCONF='tests.urls_demo')
class DashboardIntegrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='dash_tester', password='test-password-123')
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

    def test_empty_dashboard_index_redirects_to_latest_crawl(self):
        anon_resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn('/accounts/login/', anon_resp['Location'])

        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertRedirects(resp, reverse('dashboard:detail', args=[self.crawl_run.id]))

    def test_run_all_analytics_and_sql_reports(self):
        self.client.force_login(self.user)
        post_resp = self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
        self.assertEqual(post_resp.status_code, 302)

        self.assertEqual(PageRankResult.objects.filter(crawl_run=self.crawl_run).count(), 12)
        self.assertGreaterEqual(UsageSession.objects.filter(crawl_run=self.crawl_run).count(), 25)
        self.assertGreater(UsageEvent.objects.filter(session__crawl_run=self.crawl_run).count(), 25)
        self.assertGreater(TextMiningResult.objects.filter(page__crawl_run=self.crawl_run).count(), 50)

        sql_reports = get_adbms_sql_reports(self.crawl_run)
        self.assertEqual(sql_reports['pages_per_crawl'][0]['total_pages'], 12)
        self.assertTrue(len(sql_reports['most_linked_pages']) > 0)
        self.assertTrue(len(sql_reports['most_visited_pages']) > 0)

        detail_resp = self.client.get(reverse('dashboard:detail', args=[self.crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Web Intelligence Analytics Dashboard')
        self.assertContains(detail_resp, 'ADBMS SQL Relational Reports')
        self.assertContains(detail_resp, 'Most-Linked Pages')
        self.assertContains(detail_resp, 'Cross-Module Relational Page Intelligence')
        matrix = detail_resp.context['page_matrix']
        self.assertEqual(matrix.paginator.count, 12)
        self.assertIsNotNone(matrix[0]['pagerank_score'])
        self.assertTrue(len(matrix[0]['top_keywords']) > 0)

    def test_json_script_escapes_script_injection_in_page_titles(self):
        self.client.force_login(self.user)
        page = WebPage.objects.filter(crawl_run=self.crawl_run).first()
        page.title = '</script><script>alert(1)</script>'
        page.save(update_fields=['title'])

        detail_resp = self.client.get(reverse('dashboard:detail', args=[self.crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertNotContains(detail_resp, '</script><script>alert(1)')
        self.assertContains(detail_resp, '\\u003C/script\\u003E')

    def test_no_cache_headers_and_authenticated_login_redirect(self):
        login_page = self.client.get(reverse('login'))
        self.assertEqual(login_page.status_code, 200)
        self.assertIn('no-store', login_page['Cache-Control'])

        self.client.force_login(self.user)
        already_logged_in = self.client.get(f"{reverse('login')}?next=/pagerank/")
        self.assertEqual(already_logged_in.status_code, 302)
        self.assertEqual(already_logged_in['Location'], '/pagerank/')

    def test_run_all_preserves_uploaded_real_sessions(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.user)
        csv_content = (
            "visitor_pseudonym,page_url,referrer,timestamp\n"
            "real_u1,/demo/,,2026-12-06T10:00:00Z\n"
            "real_u1,/demo/courses/,/demo/,2026-12-06T10:04:00Z\n"
        ).encode('utf-8')
        upload_file = SimpleUploadedFile('real.csv', csv_content, content_type='text/csv')
        self.client.post(
            reverse('usage_mining:upload', args=[self.crawl_run.id]),
            {'log_file': upload_file, 'timeout_minutes': '30'},
        )
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=False).count(), 1)

        post_resp = self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=False).count(), 1)
        self.assertEqual(UsageSession.objects.filter(crawl_run=self.crawl_run, is_synthetic=True).count(), 0)
        self.assertEqual(PageRankResult.objects.filter(crawl_run=self.crawl_run).count(), 12)
        self.assertGreater(TextMiningResult.objects.filter(page__crawl_run=self.crawl_run).count(), 50)

    def test_pagination_across_analytics_views(self):
        self.client.force_login(self.user)
        self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))

        dash_p1 = self.client.get(reverse('dashboard:detail', args=[self.crawl_run.id]))
        self.assertEqual(dash_p1.status_code, 200)
        self.assertEqual(len(dash_p1.context['page_matrix']), 10)
        dash_p2 = self.client.get(f"{reverse('dashboard:detail', args=[self.crawl_run.id])}?page=2")
        self.assertEqual(dash_p2.status_code, 200)
        self.assertEqual(len(dash_p2.context['page_matrix']), 2)
        dash_all = self.client.get(f"{reverse('dashboard:detail', args=[self.crawl_run.id])}?per_page=all")
        self.assertEqual(dash_all.status_code, 200)
        self.assertEqual(len(dash_all.context['page_matrix']), 12)
        self.assertEqual(len(dash_all.context['sql_reports']['most_linked_pages']), 10)

        pr_p1 = self.client.get(reverse('pagerank:detail', args=[self.crawl_run.id]))
        self.assertEqual(pr_p1.status_code, 200)
        self.assertEqual(len(pr_p1.context['results']), 10)
        pr_p2 = self.client.get(f"{reverse('pagerank:detail', args=[self.crawl_run.id])}?pr_page=2&adj_page=2")
        self.assertEqual(pr_p2.status_code, 200)
        self.assertEqual(len(pr_p2.context['results']), 2)
        self.assertEqual(len(pr_p2.context['adjacency_list']), 2)

        tm_p1 = self.client.get(reverse('text_mining:detail', args=[self.crawl_run.id]))
        self.assertEqual(tm_p1.status_code, 200)
        self.assertEqual(len(tm_p1.context['page_keywords']), 10)
        self.assertEqual(len(tm_p1.context['corpus_keywords']), 10)
        tm_p2 = self.client.get(f"{reverse('text_mining:detail', args=[self.crawl_run.id])}?page=2&corpus_size=30")
        self.assertEqual(tm_p2.status_code, 200)
        self.assertEqual(len(tm_p2.context['page_keywords']), 2)
        self.assertGreater(len(tm_p2.context['corpus_keywords']), 10)

        um_p1 = self.client.get(reverse('usage_mining:detail', args=[self.crawl_run.id]))
        self.assertEqual(um_p1.status_code, 200)
        self.assertEqual(len(um_p1.context['top_pages']), 10)
        self.assertEqual(len(um_p1.context['recent_sessions']), 10)
        um_p2 = self.client.get(
            f"{reverse('usage_mining:detail', args=[self.crawl_run.id])}?pages_page=2&sessions_page=2&trans_size=30"
        )
        self.assertEqual(um_p2.status_code, 200)
        self.assertEqual(len(um_p2.context['top_pages']), 2)
        self.assertGreater(len(um_p2.context['recent_sessions']), 0)
        self.assertLessEqual(len(um_p2.context['recent_sessions']), 10)

        self.assertIsNotNone(dash_p1.context['findings'])
        self.assertIsNotNone(pr_p1.context['worked_example'])
        self.assertGreaterEqual(len(tm_p1.context['report'].topic_groups), 1)
        self.assertGreaterEqual(len(um_p1.context['report'].frequent_sequences), 1)

    def test_has_duplicate_spa_content_for_run_single_query(self):
        from pages.utils import has_duplicate_spa_content_for_run

        with self.assertNumQueries(1):
            has_duplicate_spa_content_for_run(self.crawl_run)

    def test_crawl_ledger_endpoint_returns_most_visited_and_linked(self):
        self.client.force_login(self.user)
        self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
        resp = self.client.get(reverse('dashboard:crawl_ledger', args=[self.crawl_run.id]))
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload['crawl_run_id'], self.crawl_run.id)
        self.assertGreater(len(payload['most_visited']), 0)
        self.assertGreater(len(payload['most_linked']), 0)

    def test_findings_top_distinctive_uses_max_tfidf(self):
        self.client.force_login(self.user)
        self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
        resp = self.client.get(reverse('dashboard:detail', args=[self.crawl_run.id]))
        self.assertEqual(resp.status_code, 200)
        findings = resp.context['findings']
        self.assertGreater(findings['top_distinctive']['max_tfidf'], 0.0)
        self.assertIn('simulated traffic', findings['summary_text'])

    def test_csv_exports_and_parser_strips_nav_footer(self):
        from crawler_engine.parser import parse_html

        parsed = parse_html(
            '<html><body><nav><a href="/about">NavLink</a> MenuText</nav>'
            '<main><p>Core Article</p></main>'
            '<footer>Copyright FooterText</footer></body></html>',
            'https://example.com/',
        )
        self.assertIn('Core Article', parsed.content)
        self.assertNotIn('MenuText', parsed.content)
        self.assertNotIn('FooterText', parsed.content)
        self.assertEqual(parsed.links[0][0], 'https://example.com/about')

        self.client.force_login(self.user)
        self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
        for url_name in ('websites:export_pages', 'websites:export_links', 'pagerank:export_csv'):
            csv_resp = self.client.get(reverse(url_name, args=[self.crawl_run.id]))
            self.assertEqual(csv_resp.status_code, 200)
            self.assertIn('text/csv', csv_resp['Content-Type'])

    def test_csv_export_formula_injection_streaming_and_auth(self):
        from pages.models import PageLink

        page = WebPage.objects.filter(crawl_run=self.crawl_run).first()
        page.title = '=HYPERLINK("http://evil.example","Click")'
        page.save(update_fields=['title'])
        PageLink.objects.create(
            source_page=page,
            target_page=None,
            target_url='https://example.com/out',
            anchor_text='+cmd|"/C calc"!A0',
            is_internal=False,
        )

        # Anonymous requests must redirect to login.
        for url_name in ('websites:export_pages', 'websites:export_links', 'pagerank:export_csv'):
            anon_resp = self.client.get(reverse(url_name, args=[self.crawl_run.id]))
            self.assertEqual(anon_resp.status_code, 302)

        self.client.force_login(self.user)
        self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))

        pages_resp = self.client.get(reverse('websites:export_pages', args=[self.crawl_run.id]))
        self.assertTrue(pages_resp.streaming)
        pages_body = b''.join(pages_resp.streaming_content).decode('utf-8')
        self.assertIn('id,crawl_depth,status_code,title,canonical_url', pages_body)
        self.assertIn("'=HYPERLINK(", pages_body)

        links_resp = self.client.get(reverse('websites:export_links', args=[self.crawl_run.id]))
        self.assertTrue(links_resp.streaming)
        links_body = b''.join(links_resp.streaming_content).decode('utf-8')
        self.assertIn('source_url,target_url,anchor_text,is_internal', links_body)
        self.assertIn("'+cmd|", links_body)

        pr_resp = self.client.get(reverse('pagerank:export_csv', args=[self.crawl_run.id]))
        self.assertTrue(pr_resp.streaming)
        pr_body = b''.join(pr_resp.streaming_content).decode('utf-8')
        self.assertIn('page_id,title,canonical_url,pagerank_score', pr_body)
        self.assertIn("'=HYPERLINK(", pr_body)

    def test_analytics_exceptions_return_redirect_with_warning_never_500(self):
        from unittest.mock import patch

        self.client.force_login(self.user)

        with patch('dashboard.views.calculate_and_save_pagerank', side_effect=RuntimeError('pr boom')), \
             patch('dashboard.views.generate_and_sessionize_clickstream', side_effect=RuntimeError('usage boom')), \
             patch('dashboard.views.analyze_and_save_text_mining', side_effect=RuntimeError('tm boom')):
            resp = self.client.post(reverse('dashboard:run_all', args=[self.crawl_run.id]))
            self.assertEqual(resp.status_code, 302)

        with patch('pagerank.views.calculate_and_save_pagerank', side_effect=RuntimeError('pr boom')):
            pr_resp = self.client.post(reverse('pagerank:run', args=[self.crawl_run.id]), {'damping': '0.85'})
            self.assertEqual(pr_resp.status_code, 302)

        with patch('websites.views.run_crawl', side_effect=lambda cr, **kw: type('S', (), {'status': 'completed', 'pages_crawled': 1, 'links_recorded': 0, 'errors': []})()), \
             patch('websites.views.calculate_and_save_pagerank', side_effect=RuntimeError('auto pr boom')), \
             patch('websites.views.analyze_and_save_text_mining', side_effect=RuntimeError('auto tm boom')):
            crawl_resp = self.client.post(
                reverse('websites:start_crawl', args=[self.demo_site.id]),
                {'max_pages': '10', 'max_depth': '1'},
            )
            self.assertEqual(crawl_resp.status_code, 302)
            self.crawl_run.refresh_from_db()
            self.assertEqual(self.crawl_run.status, 'completed')

    def test_elided_pagination_renders_compact_html_for_3000_rows(self):
        from django.template.loader import render_to_string
        from django.test import RequestFactory
        from pages.pagination import paginate_items

        req = RequestFactory().get('/?page=150')
        page_obj = paginate_items(req, list(range(3000)), param_name='page', size_param='per_page', default_size=10)
        rendered = render_to_string('includes/pagination.html', {'page_obj': page_obj})
        self.assertLess(len(rendered.encode('utf-8')), 60 * 1024)
        ws_ratio = sum(1 for ch in rendered if ch.isspace()) / max(len(rendered), 1)
        self.assertLess(ws_ratio, 0.20)
        self.assertIn(str(page_obj.ellipsis), rendered)

    def test_b3_db_level_pagination_constant_queries_and_small_html(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from analysis.models import PageRankResult, TextMiningResult
        from pages.models import PageLink, compute_content_hash, compute_url_hash

        def _make_run(n_pages: int, suffix: str) -> CrawlRun:
            run = CrawlRun.objects.create(
                website=self.demo_site,
                status='completed',
                max_pages=n_pages,
                max_depth=2,
                pages_crawled=n_pages,
            )
            pages = []
            for i in range(n_pages):
                url = f'https://example.com/{suffix}/page-{i}'
                text = f'Unique document {suffix} number {i} ' + ('analytics ' * 5)
                pages.append(
                    WebPage(
                        crawl_run=run,
                        url=url,
                        canonical_url=url,
                        url_hash=compute_url_hash(url),
                        title=f'Page {i}',
                        content=text,
                        content_hash=compute_content_hash(text),
                        status_code=200,
                        crawl_depth=i % 3,
                    )
                )
            WebPage.objects.bulk_create(pages, batch_size=200)
            created_pages = list(WebPage.objects.filter(crawl_run=run).order_by('id'))
            links = [
                PageLink(
                    crawl_run=run,
                    source_page=created_pages[i],
                    target_page=created_pages[(i + 1) % n_pages],
                    target_url=created_pages[(i + 1) % n_pages].canonical_url,
                    anchor_text='next',
                    is_internal=True,
                )
                for i in range(n_pages)
            ]
            PageLink.objects.bulk_create(links, batch_size=200)
            prs = [
                PageRankResult(
                    crawl_run=run,
                    page=p,
                    pagerank_score=1.0 / n_pages,
                )
                for p in created_pages
            ]
            PageRankResult.objects.bulk_create(prs, batch_size=200)
            tms = [
                TextMiningResult(
                    page=p,
                    keyword=f'kw{i % 10}',
                    term_frequency=0.1,
                    tfidf_score=0.5,
                )
                for i, p in enumerate(created_pages)
            ]
            TextMiningResult.objects.bulk_create(tms, batch_size=200)
            return run

        run_20 = _make_run(20, 'r20')
        run_200 = _make_run(200, 'r200')
        self.client.force_login(self.user)

        url_names = (
            'websites:crawl_results',
            'pagerank:detail',
            'dashboard:detail',
            'text_mining:detail',
        )
        for name in url_names:
            with CaptureQueriesContext(connection) as ctx_20:
                resp_20 = self.client.get(reverse(name, args=[run_20.id]))
            with CaptureQueriesContext(connection) as ctx_200:
                resp_200 = self.client.get(reverse(name, args=[run_200.id]))

            self.assertEqual(resp_20.status_code, 200)
            self.assertEqual(resp_200.status_code, 200)
            self.assertLessEqual(
                len(ctx_200) - len(ctx_20),
                3,
                f'{name} query count grew from {len(ctx_20)} to {len(ctx_200)}',
            )
            self.assertLess(
                len(resp_200.content),
                150 * 1024,
                f'{name} HTML size {len(resp_200.content)} >= 150KB',
            )

    def test_mysql_adbms_view_and_stored_procedure(self):
        import unittest
        from django.db import connection

        if connection.vendor != 'mysql':
            raise unittest.SkipTest('MySQL-only ADBMS view and stored procedure test')

        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT page_id, crawl_run_id, pagerank_score, total_visits '
                'FROM v_page_intelligence WHERE crawl_run_id = %s LIMIT 5',
                [self.crawl_run.id],
            )
            view_rows = cursor.fetchall()
            self.assertGreaterEqual(len(view_rows), 1)

            cursor.execute('CALL sp_crawl_summary(%s)', [self.crawl_run.id])
            proc_rows = cursor.fetchall()
            while cursor.nextset():
                pass
            self.assertEqual(len(proc_rows), 1)
            self.assertEqual(proc_rows[0][0], self.crawl_run.id)
