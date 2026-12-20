# Complete Project Q&A Guide (Page-by-Page, Easy Words + Examples)

This guide explains **every page, card, button, table, chart, and database concept** in the **Web Intelligence Platform** in plain English with real examples (like `https://books.toscrape.com/`).

---

## Page 1: Websites & BFS Crawler Console (`/websites/`)

### Q1. What is the "Register Website" card on the left?
It saves a website you want to analyze into the `websites_website` MySQL table.
- **Website Name:** Any friendly label (e.g., `books toscrape`).
- **Start URL:** The starting page (e.g., `https://books.toscrape.com/`).
- **Automatic Protections:** Only public `http://` or `https://` websites are allowed. Private/local IPs (like `127.0.0.1` or `192.168.x.x`) are blocked to prevent **SSRF** (Server-Side Request Forgery) attacks, and `robots.txt` is checked before crawling.

### Q2. What does "Run BFS Crawl & Analytics" mean?
**BFS (Breadth-First Search)** means the crawler explores **nearby pages first** before going deeper.
- **Example:** On `books.toscrape.com`, it visits the Home page first, then all category links on the Home page (*Mystery*, *Travel*, *Fiction*), and only then clicks into individual book pages inside those categories.

### Q3. What are `Max` and `D`?
- **`Max` (default `50`, allowed `1–100`):** Maximum number of pages to save in one crawl. Once it saves 50 pages, it stops.
- **`D` (Depth, default `2`, allowed `0–5`):** Maximum number of clicks away from the Start URL.
  - `D = 0`: Only the Home page.
  - `D = 1`: Home page + pages directly linked from Home.
  - `D = 2`: Up to 2 clicks from Home.

### Q4. What is "Traps (`Skip traps`)"?
Some websites generate endless URLs with `?` parameters (e.g., `?sort=price&page=99&color=blue`), called **crawler traps**.
- When **Skip traps** is checked (default), URLs containing `?query` are skipped so the crawler doesn't waste its `Max` limit on duplicate filter/search pages.

### Q5. What happens when I click `▶ Crawl`?
1. **Duplicate Guard:** Locks the website row in MySQL (`SELECT ... FOR UPDATE`) so two quick clicks cannot start two crawls on the same site.
2. **Background Queue:** Creates a `CrawlRun` (`Queued` / `pending`), starts a background worker thread (respecting `CRAWL_MAX_CONCURRENT`), and redirects you to **Crawl Results** with a live progress bar.
3. **Polite Fetch:** Downloads `robots.txt` (honoring `Crawl-delay`, treating `5xx` as blocked per RFC 9309), crawls pages (max `2 MB` each), and saves `web_pages` + `page_links` in batches.
4. **Auto-Analytics:** Automatically runs **PageRank** and **Text Mining (TF-IDF)** right after crawling finishes.

### Q6. What do Edit, Remove, and "Recent Crawl Runs" do?
- **Edit:** Updates a site's name or URL (blocked from changing the host if crawl runs already exist, to keep history consistent).
- **Remove:** Deletes the website and its cascaded crawl runs.
- **Recent Crawl Runs:** Shows every past crawl (`Status`, `Pages`, `Limits`, and **Inspect** button to view results).

---

## Page 2: Crawl Results (`/websites/crawls/<id>/`)

### Q7. What do the header and the 4 KPI cards at the top show?
- **Header (`Crawl Run #...`):** Shows the live status badge (`Queued` / `Running` / `Completed` / `Failed`), `Start URL`, `Mode`, and `Skip Query Traps: On/Off`. While `Queued` or `Running`, the page auto-polls `/websites/crawls/<id>/status/` every 2 seconds and updates a live progress bar; any `error_summary` warnings appear below the header.
- **4 KPI Cards:**
  1. **Pages Crawled:** Total unique internal pages saved in `web_pages` (with `Max` & `Depth` limits and `Export Pages CSV →`).
  2. **Total Links:** Total hyperlinks saved in `page_links` (`int` + `ext`).
  3. **Internal Links:** Links staying inside the same website (these form the directed edges for PageRank).
  4. **External Links:** Links pointing out to other domains (with `Export Links CSV →`).

### Q8. What are the "Crawled Pages (`web_pages`)" and "Extracted Hyperlinks (`page_links`)" tables?
- **Crawled Pages:** Lists each saved page's Title, Canonical URL (clickable), Depth (`D0`, `D1`, ...), HTTP Status (`200`), and cleaned text preview (`Left('content', 220)` + `truncatewords:22`, ending cleanly on a word with `...`).
- **Why can a blocked JS site still show `Status 200` and `"Client Challenge"`?** Some sites (like Khan Academy) return an HTTP `200 OK` HTML page containing a JavaScript anti-bot challenge instead of HTTP `403`. Our static HTML crawler (`requests`) records the exact `200` status code the server sent and does not bypass anti-bot challenges.
- **Extracted Hyperlinks:** Shows every `Source Page → Target Page / URL` link and its Anchor Text (the clickable link words).
- **Export CSV buttons:** Stream all rows in chunks (`chunk_size=2000`) and automatically escape dangerous spreadsheet prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) with a leading `'` so Excel never executes formulas.

---

## Page 3: PageRank & Hyperlink Graph Analysis (`/pagerank/<id>/`)

### Q9. What is PageRank in simple words?
PageRank measures **how important a page is based on which pages link to it**.
- A link from another page acts like a **vote**. Votes from important pages count more than votes from minor pages.
- **Formula:** $PR(u) = \frac{1-d}{N} + d \sum_{v \in B_u} \frac{PR(v)}{L(v)}$, where $d$ is the **Damping Factor** (`0.85` by default = 85% chance a random surfer clicks a link, 15% chance they jump to a random page).

### Q10. What do the 4 KPI cards on the PageRank page mean?
- **Graph Nodes:** Total crawled internal pages in the link graph.
- **Directed Edges:** Total unique internal `Source → Target` links between those pages.
- **Top PageRank:** Highest PageRank score (e.g., `/index.html` at `0.020347`).
- **Top In-Degree:** Most incoming links to a single page (e.g., `50`).

### Q11. What is the difference between `In-Degree` and `PageRank Score`?
- **In-Degree:** Raw count of incoming links (e.g., 50 pages link to `/index.html`).
- **Out-Degree:** Count of outgoing links leaving that page.
- **PageRank Score:** Weighted importance — a page with 5 links from top hubs can beat a page with 10 links from dead-end pages.

### Q12. What are "Worked PageRank Iterations" and "Directed Graph Adjacency List"?
- **Worked PageRank Iterations:** Shows step-by-step math (`Iteration 0 → Iteration 1 → Iteration 2`) for both a **Top-5 Subgraph** of your site and a **Fixed 4-Node Textbook Example (`A, B, C, D`)** so you can verify the formula by hand in a viva.
- **Directed Graph Adjacency List:** Shows each page and its outgoing neighbor links. Click **`+N more`** to fetch all remaining neighbors via JSON (`/pagerank/<id>/neighbors/<page_id>/`), or click **Export CSV**.

---

## Page 4: Web Usage Mining & Session Analytics (`/usage/<id>/`)

### Q13. What is the difference between "Upload Clickstream Log (Real)" and "Generate Synthetic Usage Data"?
- **Real Log Upload:** Upload a `.csv` or `.json` server/clickstream log with 4 columns: `visitor_pseudonym, page_url, referrer, timestamp`. Real uploaded sessions are marked `is_synthetic=False` and are **never overwritten** if you later run synthetic generation.
- **Synthetic Simulation:** When you don't have real server logs, the platform simulates visitors walking across your crawled link graph. **Data Honesty:** Because synthetic walks follow the site's links, PageRank and synthetic visits correlate by construction — the UI labels Real vs. Synthetic counts clearly.
- **Sample CSV button:** Downloads a ready-to-use example CSV formatted for your crawled site's URLs.

### Q14. What do the 6 KPI cards mean?
- **Sessions:** Total visitor visits grouped by the **inactivity timeout** (default `30 minutes` — if a visitor pauses > 30 min, the next click starts a new session).
- **Page Views:** Total page hits (`usage_events`).
- **Visitors:** Unique `visitor_pseudonym` values.
- **Pages / Session:** Average pages viewed per session.
- **Avg Duration:** Average time between a session's first and last click.
- **Bounce Rate:** Percentage of **1-page sessions** (visitors who opened 1 page and left without clicking anything else — always `0%–100%`).

### Q15. What are "Page Visit Breakdown", "Top Navigation Transitions", "Frequent 3-Page Navigation Sequences", and "Recent Visitor Sessions"?
- **Page Visit Breakdown:** Most visited pages + unique sessions per page.
- **Top Navigation Transitions:** Most common 2-step jumps (`From Page → To Page`, e.g., `Home → Mystery`).
- **Frequent 3-Page Navigation Sequences:** Most common 3-step paths (`Home → Books → Travel`), computed over the latest 500 sessions (bounded by `USAGE_MAX_EVENTS=200000`).
- **Recent Visitor Sessions:** Individual session rows showing `Type` (`Real Log` vs `Synthetic`), Visitor, Duration, Pages, and full navigation path. Every table has an **Export CSV** button.

---

## Page 5: Web Content Mining & TF-IDF Analysis (`/text-mining/<id>/`)

### Q16. What is TF-IDF in simple words?
**TF-IDF (Term Frequency – Inverse Document Frequency)** finds words that are **important on one page, but NOT common across every page**.
- **Example:** On `books.toscrape.com`, the word *"price"* or *"books"* appears everywhere, so it gets a low score. Words like *"murder"* and *"mystery"* appear mostly on the Mystery page, so they get a high TF-IDF score!
- **Boilerplate Stripping:** Before counting words, `<nav>`, `<footer>`, and sidebars (`<aside>`/`<header>` outside `<main>`/`<article>`) are removed so menu links don't pollute keywords.
- **SPA Deduplication:** Identical pages (detected via `content_hash`) are collapsed before TF-IDF so single-page apps don't crash `max_df` pruning.

### Q17. What do the 4 KPI cards and tables show?
- **Pages Analyzed / Unique Keywords / Keyword Records / Topic Sections:** Totals for the crawl run.
- **`Top-K` setting (`5–30`, default `15`):** How many top keywords to save per page.
- **Top Corpus Keywords:** Highest-scoring words across the entire crawled site.
- **URL Section Topic Groups:** Groups pages by their URL folder (e.g., `/catalogue/category/books/`), showing average PageRank, total visits, and representative keywords — capped at the **top 25 sections** plus an `(other N sections)` summary row so huge sites never bloat the page.
- **Per-Page Top Keywords:** Each page's top keywords with `TF` (raw count) and `TF-IDF` score, plus CSV exports.

---

## Page 6: Web Intelligence Analytics Dashboard (`/dashboard/<id>/`)

### Q18. What does "Run All Analytics" do, and what changes on the 6 KPI cards?
Think of **`▶ Run All Analytics`** as a **"Calculate Everything" button**. Crawling saves pages, links, PageRank, and keywords — but **not** visitor traffic yet. Clicking **Run All Analytics** runs PageRank, Usage Mining (synthetic if no real logs were uploaded; real logs are never overwritten), and Text Mining together:
- **Pages Crawled / Hyperlinks / Keywords / Websites:** Already populated by the crawl (`Keywords` refreshes).
- **Sessions & Page Views:** Jump from `0` to the simulated/uploaded totals (for example on `edx.org`: **`25 unique visitors`** made **`35 sessions`** — because some returned >30 minutes later — generating **`149 page views`** and **`Bounce: 8.6% (3 of 35 · 1-page)`**, meaning 3 visits stopped after 1 page).

### Q19. What do the 3 Dashboard Charts show (with `edx.org` examples)?
1. **PageRank vs. Traffic:** Compares link importance (purple bars) vs. visitor hits (green line) for the top 15 pages. *(If a site's header/footer menu links to all top categories equally, those top bars have nearly the same height, e.g. `~0.0233`.)*
2. **Top Keywords:** Top **distinctive** topic words by **TF-IDF** (not raw word count — common words like `"course"` score low while specific terms like `blockchain`, `quantum`, `aerospace` score high).
3. **Crawl Depth:** Breakdown of pages at `Depth 0`, `Depth 1`, etc. *(If you set Depth 3 on `edx.org` with `Max = 100`, only `Depth 0` and `Depth 1` appear because the Home page already had 100+ links and hit the 100-page cap at Depth 1.)*

### Q20. What are "Key Takeaways" and `Link-to-Traffic Match (r)`?
- Picks the **#1 PageRank page** (most linked), **#1 Visited page** (most traffic), and **#1 Keyword-Rich page** (highest TF-IDF).
- **Spearman `r` (`-1.0` to `+1.0`):** Checks *"Do pages with more links also get more clicks?"* For example, `r = 0.625 (Strong)` means well-linked pages are also getting the most visitor traffic (marked *simulated traffic* when synthetic).

### Q21. What is "Cross-Module Relational Page Intelligence"?
It joins **all 4 core tables** (`web_pages + pagerank_results + usage_events + text_mining_results`) in SQL with **AJAX search** (updates just the table without reloading the whole page) and DB-level pagination (`Rows: 10 | 30 | 50 | All`), showing each page's Depth, In-Degree, PageRank, Visits, and Top 4 Keywords in one row. Hovering the **`PageRank`** heading shows the formula (`PR(u) = (1-d)/N + d · Σ(PR(v)/L(v))`), hovering any PageRank value shows its incoming-link summary, and **See step-by-step iterations →** jumps directly to `#worked-iterations` on the PageRank page.

### Q21B. What is "ADBMS SQL Relational Reports"?
Shows live MySQL aggregation reports (each with a **`</> View SQL`** toggle for viva/demos):
1. **Depth & Authority (`GROUP BY + AVG`):** Groups pages by `BFS Depth` and shows `Total Pages`, `Avg PageRank` with exact math (`SUM(PR) ÷ pages` shown both below the value and on hover — e.g., on MIT OCW: `0.283471 ÷ 1` at Depth 0 and `0.716529 ÷ 49 = 0.014623` at Depth 1; notice `0.283471 + 0.716529 = 1.000000`), and `Total Visits`. Hovering **`Avg PageRank`** shows `SUM(pagerank_score) / total_pages`.
2. **Most-Linked Pages (`INNER JOIN`):** Ranks target pages by incoming internal links (`IN-LINKS`).
3. **Most-Visited Pages (`ORDER BY`):** Ranks crawled URLs by total visitor hits (`ORDER BY visits DESC`).

---

## Page 7: In-App Guide (`/guide/`) & ADBMS Highlights (For Viva)

### Q22. What is the In-App Guide?
Accessible from **Guide** in the footer on every page (`/guide/`), it provides a **6-level learning path (`L0–L5`)** with interactive `<details>` self-check quizzes, 10 inline SVG diagrams, a **Business Conditions** table synced live to code constants, a Glossary, FAQ, and a 10-minute Demo Script.

### Q23. Key ADBMS & Engineering Highlights to mention in Viva
1. **SHA-256 Hashes (`url_hash`, `content_hash`):** `url_hash` enforces `UNIQUE(crawl_run_id, url_hash)` in MySQL InnoDB without exceeding index length limits on long URLs; `content_hash` detects identical SPA pages via SQL `GROUP BY` without loading HTML text into RAM.
2. **Denormalized `page_links.crawl_run_id` + Composite Indexes:** Avoids extra joins through `web_pages` (`idx_pagelink_crawl_internal` improves `EXPLAIN` `filtered` from `10.0` to `100.0`).
3. **MySQL View & Stored Procedure (Migration `0006`):** `v_page_intelligence` (uses a correlated subquery for visit counts) and `sp_crawl_summary(IN p_crawl_run_id BIGINT)` are created automatically by Django migrations on MySQL.
4. **Transactions & Concurrency:** `transaction.atomic()` + `select_for_update()` prevents duplicate crawls; `threading.BoundedSemaphore` enforces `CRAWL_MAX_CONCURRENT`; stale `pending`/`running` runs are marked `failed` automatically.
5. **Security & Scalability:** SSRF DNS/IP validation on every redirect hop, RFC 9309 `robots.txt` compliance, formula-safe streaming CSV exports, `json_script` XSS protection, and constant-query SQL pagination (`20` vs `200` pages).
