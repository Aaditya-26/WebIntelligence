# In-App Guide Plan

## Files to Create
- `guide/__init__.py`, `guide/apps.py`, `guide/urls.py`, `guide/views.py`, `guide/content.py`
- `templates/guide/index.html`, `templates/guide/section.html`, `templates/guide/business_conditions.html`
- `static/guide/guide.css`, `static/guide/guide.js`
- `tests/test_guide.py`

## Files to Touch (Additive Only)
- `config/settings.py`: append `'guide.apps.GuideConfig'` to `INSTALLED_APPS`
- `config/urls.py`: add `path('guide/', include('guide.urls'))`
- `templates/base.html`: add `"Guide"` link in `.wi-footer` next to the tech stack list

## Page Outline (`/guide/` & `/guide/<slug>/`)
- `/guide/` (Overview + 6-level Learning Path L0–L5 + quick-jump cards)
- `/guide/l0-start-here/` (Web basics, web mining overview, 10-minute quick start, self-check)
- `/guide/l1-ui-tour/` (Page-by-page UI & button walkthrough + self-check)
- `/guide/l2-modules/` (Crawling, PageRank, Usage Mining, Text Mining deep dives + inline SVGs)
- `/guide/l3-connections/` (End-to-end page trace + Dashboard Findings + Spearman + caveat)
- `/guide/l4-data-adbms/` (ER diagram, tables/columns, indexes, MySQL View & Stored Proc, SQL)
- `/guide/l5-engineering/` (Architecture, state machine, security, scalability, testing, deploy, extend)
- `/guide/business-conditions/` (Live-constant table of all business rules & limits)
- `/guide/glossary/` (>=30 terms), `/guide/faq/` (Troubleshooting), `/guide/demo-roadmap/`

## Tests (`tests/test_guide.py`)
- Auth checks (302 anonymous, 200 logged in) on `/guide/` and all slugs
- Footer Guide link present on dashboard, websites, pagerank, usage, text-mining
- Existing named URLs smoke check; `#anchor` integrity; `file:function` existence check
- Business Conditions values match live `settings` & code constants; no external URLs in guide templates; `<= 3` queries on guide pages; `makemigrations --check` clean

## Risks
- Hardcoded numbers drifting from settings -> mitigated by reading live constants in `guide/views.py`
- Query count > 3 -> mitigated by static/Python guide data with zero model queries beyond auth
