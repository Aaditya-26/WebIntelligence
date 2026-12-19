# Guide Research Audit (Read-Only Observations)

1. `CRAWL_MAX_CONCURRENT` is defined in `config/settings.py` (default `1`) and `.env.example`, while `websites/views.py:start_crawl_view` currently enforces one active crawl per website via `CrawlRun.objects.filter(website=locked_website, status='running').exists()`.
2. `docs/project_report.md` lists `53` automated tests; after add-on tasks T9–T13, the suite now runs `57` tests (and more with `test_guide.py`).
3. `README.md` shows `python manage.py migrate` without noting that `manage.py` lives inside `webintelligence/` while `.venv` sits one level up.
4. `websites/models.py` still defines `('demo', 'Local Demo Website')` on `Website.analysis_mode` (schema preserved), gated by `settings.ALLOW_DEMO_MODE` (`False` in production, `True` only in `PlatformTestRunner`).
5. `templates/base.html` loads Bootstrap and Chart.js from external CDNs for the main app; the new `guide` templates/static assets will use zero external URLs.
