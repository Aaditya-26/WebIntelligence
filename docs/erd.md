# Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    websites_website ||--o{ websites_crawlrun : "has"
    websites_crawlrun ||--o{ web_pages : "collects"
    websites_crawlrun ||--o{ page_links : "records"
    websites_crawlrun ||--o{ pagerank_results : "scores"
    websites_crawlrun ||--o{ usage_sessions : "tracks"
    web_pages ||--o{ page_links : "source_page"
    web_pages ||--o{ page_links : "target_page"
    web_pages ||--o{ pagerank_results : "ranked_in"
    web_pages ||--o{ text_mining_results : "keywords_for"
    web_pages ||--o{ usage_events : "visited_page"
    usage_sessions ||--o{ usage_events : "contains"

    websites_website {
        bigint id PK
        varchar name
        varchar start_url
        varchar allowed_host
        varchar analysis_mode
        boolean is_active
    }
    websites_crawlrun {
        bigint id PK
        bigint website_id FK
        varchar status
        int max_pages
        int max_depth
        boolean skip_query_urls
        int pages_crawled
        datetime started_at
        datetime completed_at
    }
    web_pages {
        bigint id PK
        bigint crawl_run_id FK
        varchar canonical_url
        char url_hash
        varchar title
        longtext content
        char content_hash
        int crawl_depth
        int status_code
    }
    page_links {
        bigint id PK
        bigint crawl_run_id FK
        bigint source_page_id FK
        bigint target_page_id FK
        varchar target_url
        varchar anchor_text
        boolean is_internal
    }
    pagerank_results {
        bigint id PK
        bigint crawl_run_id FK
        bigint page_id FK
        decimal pagerank_score
        int in_degree
        int out_degree
    }
    usage_sessions {
        bigint id PK
        bigint crawl_run_id FK
        varchar visitor_pseudonym
        datetime start_time
        datetime end_time
        boolean is_synthetic
    }
    usage_events {
        bigint id PK
        bigint session_id FK
        bigint page_id FK
        varchar page_url
        datetime timestamp
    }
    text_mining_results {
        bigint id PK
        bigint page_id FK
        varchar keyword
        decimal term_frequency
        decimal tfidf_score
    }
```

## ADBMS Database Objects (MySQL)

- **View `v_page_intelligence`**: Joins `web_pages`, `websites_crawlrun`, `websites_website`, and `pagerank_results` with a correlated `usage_events` visit count subquery.
- **Stored Procedure `sp_crawl_summary(IN p_crawl_run_id BIGINT)`**: Aggregates crawled pages, `page_links`, `usage_sessions`, and distinct TF-IDF keywords for a single crawl run.
- **Created by Migration**: `websites/migrations/0006_adbms_view_and_proc.py` (reversible `RunPython` guarded by `connection.vendor == 'mysql'`).
