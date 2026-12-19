| ID | Status | Files | Tests added | Verified by |
| :--- | :--- | :--- | :--- | :--- |
| F1 | Done | `usage_mining/analyzer.py`, `tests/test_usage_mining.py` | `bounce_rate <= 100` assertion | `manage.py test tests.test_usage_mining` (5 OK) |
| F2 | Done | `config/settings.py`, `config/test_runner.py`, `websites/services.py`, `websites/views.py`, `templates/websites/crawl_results.html` | pending guard, stale pending, `CrawlConcurrencyTransactionTests` | `manage.py test tests.test_crawler` (24 OK) |
| F3 | Done | `crawler_engine/crawler.py`, `websites/views.py`, `tests/test_crawler.py` | `test_f3_robots_503_zero_pages_marks_failed_and_analytics_errors_persisted` | `manage.py test tests.test_crawler tests.test_dashboard` (40 OK) |
| F4 | Done | `text_mining/analyzer.py`, `tests/test_text_mining.py` | `test_f4_blank_content_hash_fallback_dedupes_identical_pages` | Full suite: `manage.py test` (70 OK) |
| F5 | Done | `scripts/package.py`, `tests/test_hygiene.py` | `test_f5_package_exclude_list` | `scripts/package.py` (0 excluded) + `tests.test_hygiene` (5 OK) |
| F6 | Done | `docs/project_report.md` | — | Rebuilt Mermaid, ER, ADBMS, 15 viva Q&A, Guide section |
| F7 | Done | `tests/test_crawler.py`, `tests/test_usage_mining.py` | MySQL vendor skip on backfill test | `manage.py test tests.test_crawler tests.test_usage_mining` (30 OK) |
| F8 | Done | `usage_mining/`, `pagerank/`, `text_mining/`, `guide/`, `templates/guide/`, `docs/GUIDE_AUDIT.md`, `tests/test_guide.py` | `test_f8_levels_have_self_checks_and_rendered_cdn_allowlist` | `manage.py test tests.test_guide` (10 OK) |
| F9 | Done | `tests/test_hygiene.py` | `ExportEndpointsAndStreamCsvTests` (2 tests, 6 endpoints + `stream_csv_response`) | `manage.py test tests.test_hygiene` (7 OK) |
| F10 | Done | `pagerank/views.py`, `tests/test_pagerank.py` | Wrong-run & missing-page 404 assertions | `manage.py test tests.test_pagerank` (3 OK) |
| F11 | Done | `requirements-deploy.txt`, `config/db_options.py`, `config/settings.py`, `Dockerfile`, `.env.example`, `README.md`, `tests/test_hygiene.py` | `DbOptionsTests.test_f11_get_mysql_options_ssl_precedence` | `manage.py test tests.test_hygiene` (8 OK) |
| F12 | Done | — | — | `manage.py test` (75 OK on MySQL), `makemigrations --check`, `check --deploy`, `package.py` |
| F13 | Done | `FIXES_REPORT.md` | — | Line count <= 25 |

Unverified / skipped:
- `pyflakes` is not installed in `.venv` (`No module named pyflakes`).
- `Dockerfile` build/runtime was not executed locally (no Docker daemon run in verification).
