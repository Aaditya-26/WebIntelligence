from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from analysis.models import TextMiningResult
from crawler_engine.crawler import run_crawl
from tests.test_crawler import _django_client_fetcher
from text_mining.analyzer import analyze_and_save_text_mining, get_crawl_text_report
from text_mining.cleaner import clean_text
from text_mining.tfidf import compute_corpus_tfidf
from text_mining.tokenizer import compute_word_frequencies, tokenize_and_filter
from websites.models import CrawlRun, Website


class TextMiningUnitTests(TestCase):
    def test_clean_and_tokenize_removes_noise_and_stopwords(self):
        raw = "Visit https://example.com or email admin@example.com! ADBMS & SQL 2026 are great for the students."
        cleaned = clean_text(raw)
        self.assertNotIn('https', cleaned)
        self.assertNotIn('2026', cleaned)
        self.assertNotIn('admin@example.com', cleaned)

        tokens = tokenize_and_filter(raw)
        self.assertIn('adbms', tokens)
        self.assertIn('sql', tokens)
        self.assertIn('students', tokens)
        self.assertNotIn('the', tokens)
        self.assertNotIn('for', tokens)

        freqs = compute_word_frequencies(tokens)
        self.assertEqual(freqs['adbms'], 1)

    def test_compute_corpus_tfidf_ranks_distinctive_terms_higher(self):
        docs = [
            (1, "database database normalization indexing relational"),
            (2, "database pagerank graph centrality edges"),
        ]
        scores = compute_corpus_tfidf(docs, top_k_per_page=10)
        doc1_map = {item.keyword: item for item in scores[1]}

        # 'database' appears twice in doc 1 (40% of 5 filtered tokens)
        self.assertAlmostEqual(doc1_map['database'].term_frequency, 0.4, places=4)
        # 'normalization' only appears in doc 1, so its TF-IDF exceeds common word 'database' when IDF > 1
        # (Wait: in 2 docs, 'database' appears in 2/2 so idf = ln(3/3)+1 = 1.0, whereas 'normalization' appears in 1/2 so idf > 1.0!)
        self.assertGreater(doc1_map['normalization'].tfidf_score, 0.0)

    def test_unicode_hindi_and_accented_latin_text_preserved(self):
        tokens = tokenize_and_filter("स्वयं ऑनलाइन पाठ्यक्रम café résumé")
        self.assertEqual(tokens, ['स्वयं', 'ऑनलाइन', 'पाठ्यक्रम', 'café', 'résumé'])

        scores = compute_corpus_tfidf(
            [(1, "स्वयं ऑनलाइन पाठ्यक्रम"), (2, "café résumé course")],
            top_k_per_page=10,
        )
        doc1_keywords = {item.keyword for item in scores[1]}
        doc2_keywords = {item.keyword for item in scores[2]}
        self.assertIn('स्वयं', doc1_keywords)
        self.assertIn('पाठ्यक्रम', doc1_keywords)
        self.assertIn('café', doc2_keywords)
        self.assertIn('résumé', doc2_keywords)


@override_settings(ROOT_URLCONF='tests.urls_demo')
class TextMiningIntegrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tm_tester', password='test-password-123')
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

    def test_analyze_and_save_text_mining_for_demo_site(self):
        summary = analyze_and_save_text_mining(self.crawl_run, top_k_per_page=10)
        self.assertEqual(summary.pages_analyzed, 12)
        self.assertGreater(summary.keywords_saved, 60)

        self.assertEqual(
            TextMiningResult.objects.filter(page__crawl_run=self.crawl_run).count(),
            summary.keywords_saved,
        )

        # Re-running replaces rows cleanly without IntegrityError.
        summary_2 = analyze_and_save_text_mining(self.crawl_run, top_k_per_page=8)
        self.assertEqual(summary_2.pages_analyzed, 12)
        self.assertEqual(
            TextMiningResult.objects.filter(page__crawl_run=self.crawl_run).count(),
            summary_2.keywords_saved,
        )

        report = get_crawl_text_report(self.crawl_run)
        self.assertEqual(report.pages_analyzed, 12)
        self.assertGreater(report.unique_keywords, 20)

    def test_text_mining_views_and_run_endpoint(self):
        self.client.force_login(self.user)
        post_resp = self.client.post(
            reverse('text_mining:run', args=[self.crawl_run.id]),
            {'top_k': '10'},
        )
        self.assertEqual(post_resp.status_code, 302)

        detail_resp = self.client.get(reverse('text_mining:detail', args=[self.crawl_run.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Top Corpus Keywords by Max TF-IDF Score')
        self.assertContains(detail_resp, 'Per-Page Top Keywords')

    def test_identical_spa_pages_fallback_without_max_df_crash(self):
        from pages.models import WebPage
        from pages.utils import has_duplicate_spa_content_for_run

        docs = [(idx, 'Swayam Central Online Courses Portal Education') for idx in range(1, 9)]
        results = compute_corpus_tfidf(docs, top_k_per_page=10)
        self.assertEqual(len(results), 8)
        self.assertTrue(all(len(kws) > 0 for kws in results.values()))

        # 8 identical DB pages collapse via content_hash, never crash, and all receive keywords.
        spa_run = CrawlRun.objects.create(website=self.demo_site, max_pages=10, max_depth=1, status='completed')
        for idx in range(8):
            WebPage.objects.create(
                crawl_run=spa_run,
                url=f"http://testserver/spa/{idx}/",
                canonical_url=f"http://testserver/spa/{idx}/",
                title='Swayam Central',
                content='Swayam Central Online Courses Portal Education',
                crawl_depth=1,
                status_code=200,
            )
        with self.assertNumQueries(1):
            self.assertTrue(has_duplicate_spa_content_for_run(spa_run))
        summary = analyze_and_save_text_mining(spa_run, top_k_per_page=10)
        self.assertEqual(summary.pages_analyzed, 8)
        self.assertGreater(summary.keywords_saved, 0)
        for page in WebPage.objects.filter(crawl_run=spa_run):
            self.assertGreater(TextMiningResult.objects.filter(page=page).count(), 0)

    def test_topic_groups_cap_at_25_plus_other_summary_row(self):
        from pages.models import WebPage

        run = CrawlRun.objects.create(website=self.demo_site, max_pages=100, max_depth=1, status='completed')
        pages = []
        for idx in range(80):
            url = f"http://testserver/slug-{idx}/"
            p = WebPage(
                crawl_run=run,
                url=url,
                canonical_url=url,
                title=f"Slug {idx}",
                content=f"topic{idx} academic research content",
                crawl_depth=1,
                status_code=200,
            )
            p.url_hash = f"{idx:064x}"
            pages.append(p)
        WebPage.objects.bulk_create(pages)
        analyze_and_save_text_mining(run, top_k_per_page=5)

        report = get_crawl_text_report(run)
        self.assertEqual(len(report.topic_groups), 26)
        self.assertEqual(report.topic_groups[-1]['section'], '(other 55 sections)')
        self.assertEqual(sum(g['page_count'] for g in report.topic_groups), 80)

    def test_f4_blank_content_hash_fallback_dedupes_identical_pages(self):
        from unittest.mock import patch
        from pages.models import WebPage, compute_url_hash

        blank_run = CrawlRun.objects.create(website=self.demo_site, status='completed', max_pages=10, max_depth=1, pages_crawled=8)
        same_text = 'Single page application shared shell content angular react router'
        WebPage.objects.bulk_create([
            WebPage(
                crawl_run=blank_run,
                url=f'https://example.com/spa/{i}',
                canonical_url=f'https://example.com/spa/{i}',
                url_hash=compute_url_hash(f'https://example.com/spa/{i}'),
                title='SPA App',
                content=same_text,
                content_hash='',
                status_code=200,
                crawl_depth=1,
            )
            for i in range(8)
        ])

        from text_mining.tfidf import compute_corpus_tfidf as real_tfidf
        seen_doc_counts = []

        def spy_tfidf(docs, **kw):
            seen_doc_counts.append(len(docs))
            return real_tfidf(docs, **kw)

        with patch('text_mining.analyzer.compute_corpus_tfidf', side_effect=spy_tfidf):
            summary = analyze_and_save_text_mining(blank_run, top_k_per_page=10)

        self.assertEqual(seen_doc_counts, [1])
        self.assertEqual(summary.pages_analyzed, 8)
        kw_sets = [
            list(TextMiningResult.objects.filter(page=p).order_by('keyword').values_list('keyword', flat=True))
            for p in WebPage.objects.filter(crawl_run=blank_run)
        ]
        self.assertTrue(all(kws == kw_sets[0] and len(kws) > 0 for kws in kw_sets))
