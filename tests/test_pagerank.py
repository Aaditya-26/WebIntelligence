from django.contrib.auth import get_user_model
import networkx as nx
from django.test import TestCase, override_settings
from django.urls import reverse

from analysis.models import PageRankResult
from crawler_engine.crawler import run_crawl
from pagerank.algorithm import calculate_and_save_pagerank, compute_iterative_pagerank
from pagerank.graph_builder import build_hyperlink_graph, get_adjacency_list
from tests.test_crawler import _django_client_fetcher
from websites.models import CrawlRun, Website


class PageRankAlgorithmTests(TestCase):
    def test_iterative_pagerank_matches_networkx_including_dangling_nodes(self):
        graph = nx.DiGraph()
        graph.add_edges_from([
            (1, 2),
            (1, 3),
            (2, 3),
            (3, 1),
            (4, 3),
        ])
        graph.add_node(5)  # Dangling isolated node

        iterative_scores, iterations = compute_iterative_pagerank(graph, damping=0.85, tol=1e-10)
        nx_scores = nx.pagerank(graph, alpha=0.85, tol=1e-10)

        self.assertGreater(iterations, 0)
        self.assertAlmostEqual(sum(iterative_scores.values()), 1.0, places=6)
        for node in graph.nodes():
            self.assertAlmostEqual(iterative_scores[node], nx_scores[node], places=6)


@override_settings(ROOT_URLCONF='tests.urls_demo')
class DemoPageRankIntegrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='pr_tester', password='test-password-123')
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

    def test_calculate_and_save_pagerank_for_demo_site(self):
        summary = calculate_and_save_pagerank(self.crawl_run, damping=0.85)
        self.assertEqual(summary.total_nodes, 12)
        self.assertEqual(summary.results_saved, 12)
        self.assertGreater(summary.total_edges, 20)

        results = PageRankResult.objects.filter(crawl_run=self.crawl_run)
        self.assertEqual(results.count(), 12)
        total_score = sum(float(r.pagerank_score) for r in results)
        self.assertAlmostEqual(total_score, 1.0, places=5)

        # Verify adjacency list and NetworkX parity.
        graph = build_hyperlink_graph(self.crawl_run)
        adj = get_adjacency_list(graph)
        self.assertEqual(len(adj), 12)
        nx_scores = nx.pagerank(graph, alpha=0.85)
        for res in results:
            self.assertAlmostEqual(float(res.pagerank_score), nx_scores[res.page_id], places=6)

        # Re-running PageRank on the same crawl run replaces rows cleanly.
        summary_2 = calculate_and_save_pagerank(self.crawl_run, damping=0.80)
        self.assertEqual(summary_2.results_saved, 12)
        self.assertEqual(PageRankResult.objects.filter(crawl_run=self.crawl_run).count(), 12)

    def test_pagerank_views_and_run_endpoint(self):
        self.client.force_login(self.user)
        post_resp = self.client.post(
            reverse('pagerank:run', args=[self.crawl_run.id]),
            {'damping': '0.50'},
        )
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(PageRankResult.objects.filter(crawl_run=self.crawl_run).count(), 12)
        self.assertEqual(str(PageRankResult.objects.filter(crawl_run=self.crawl_run).first().damping_factor), '0.50')

        detail_resp = self.client.get(reverse('pagerank:detail', args=[self.crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'value="0.50"')
        self.assertContains(detail_resp, 'PageRank Score vs. In-Degree Comparison')
        self.assertContains(detail_resp, 'Directed Graph Adjacency List')

        adj_csv = self.client.get(reverse('pagerank:export_adjacency_csv', args=[self.crawl_run.id]))
        self.assertEqual(adj_csv.status_code, 200)
        adj_body = b''.join(adj_csv.streaming_content).decode('utf-8')
        self.assertIn('source_page_id,source_title,source_url,target_page_id,target_title,target_url', adj_body)

        first_page_id = detail_resp.context['adjacency_list'][0]['page_id']
        nb_resp = self.client.get(reverse('pagerank:neighbors_json', args=[self.crawl_run.id, first_page_id]))
        self.assertEqual(nb_resp.status_code, 200)
        self.assertIn('neighbors', nb_resp.json())

        other_run = CrawlRun.objects.create(website=self.crawl_run.website, status='completed', max_pages=5, max_depth=1)
        wrong_run_resp = self.client.get(reverse('pagerank:neighbors_json', args=[other_run.id, first_page_id]))
        self.assertEqual(wrong_run_resp.status_code, 404)
        missing_page_resp = self.client.get(reverse('pagerank:neighbors_json', args=[self.crawl_run.id, 999999]))
        self.assertEqual(missing_page_resp.status_code, 404)
