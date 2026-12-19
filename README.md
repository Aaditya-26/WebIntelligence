# Web Intelligence Platform

An MCA ADBMS project built with **Django 5.2**, **MySQL**, **NetworkX**, **Pandas**, and **scikit-learn** that performs polite BFS web crawling, PageRank authority analysis, Web Usage Mining (real log ingestion + synthetic sessionization), and TF-IDF Text Mining.

## Features

- **Website & BFS Crawler Console**: Register target websites with SSRF/DNS validation, configure `max_pages`, `max_depth`, and `skip_query_urls` trap filtering, run background crawls with live progress polling, and export pages/links to CSV (formula-injection hardened).
- **PageRank Authority Analysis**: Iterative power-iteration PageRank matching NetworkX, redirect alias resolution, 4-node worked example, DB-paginated adjacency list, and CSV export.
- **Web Usage Mining**: Real CSV/JSON clickstream upload (preserved across synthetic runs), SQL-aggregated KPIs and top pages, bounded Pandas path/sequence analysis (`USAGE_MAX_EVENTS`), and bounce-rate / entry-exit metrics.
- **TF-IDF Text Mining**: Boilerplate-stripped HTML extraction (`<nav>`, `<footer>`, non-main `<header>`/`<aside>`), duplicate SPA content collapsing (`content_hash`), automatic `max_df` fallback, and capped URL-section topic groups.
- **ADBMS Relational Layer**: MySQL `VIEW v_page_intelligence`, stored procedure `sp_crawl_summary(IN p_crawl_run_id BIGINT)`, composite indexes (`idx_pagelink_crawl_internal`, `idx_webpage_crawl_content_hash`, `idx_crawlrun_status_created`), and scoped SQL queries (`docs/adbms_queries.sql`).
- **In-App Guide**: Built-in documentation at `/guide/` (linked from the footer on every page) covering a 6-level learning path, live Business Conditions, SVG diagrams, Glossary, and FAQ.

## Setup

1. Copy `.env.example` to `.env` and configure your MySQL credentials, `SECRET_KEY`, `DEBUG`, and `ALLOWED_HOSTS`.
2. Install dependencies (`requirements.txt` lists direct dependencies you install; `requirements-lock.txt` records the exact tested freeze):
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
3. Run migrations (this also creates `v_page_intelligence` and `sp_crawl_summary` on MySQL):
   ```powershell
   .venv\Scripts\python.exe manage.py migrate
   ```
4. Create a superuser and start the server:
   ```powershell
   .venv\Scripts\python.exe manage.py createsuperuser
   .venv\Scripts\python.exe manage.py runserver
   ```

## Useful Management Commands

- `python manage.py test` — Run all 53 automated tests (network-independent).
- `python manage.py mark_stale_crawls` — Mark stale `running` crawls older than `CRAWL_STALE_MINUTES` (default 30) as `failed`.
- `python manage.py setup_adbms_objects` — Re-create `v_page_intelligence` and `sp_crawl_summary` on MySQL.

## Deploy (Docker/Render/Aiven)

The `Dockerfile` installs `requirements-deploy.txt`, collects static files, runs as non-root `appuser`, exposes a `/accounts/login/` `HEALTHCHECK`, and runs `manage.py migrate --noinput` before starting Gunicorn.

Required environment variables in production:
- `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=.onrender.com`
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`
- `DB_SSL_REQUIRED=True` (for managed MySQL like Aiven) or `DB_SSL_CA=/path/to/ca.pem`
- `CRAWL_SYNC=False`, `CRAWL_MAX_CONCURRENT=1`, `USAGE_MAX_EVENTS=200000`
- `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000`
