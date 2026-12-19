from dataclasses import dataclass, field
from decimal import Decimal
from urllib.parse import urlparse

from django.db import transaction
from django.db.models import Avg, Count, Max

from analysis.models import PageRankResult, TextMiningResult
from pages.models import WebPage, compute_content_hash
from pages.utils import build_page_label_map
from usage_mining.models import UsageEvent
from websites.models import CrawlRun

from .tfidf import compute_corpus_tfidf

TOP_K_MIN = 5
TOP_K_MAX = 30
TOP_K_DEFAULT = 15
MAX_TOPIC_GROUPS = 25


@dataclass
class TextMiningSummary:
    crawl_run_id: int
    pages_analyzed: int
    keywords_saved: int
    top_k_per_page: int


@dataclass
class TextMiningReport:
    crawl_run_id: int
    pages_analyzed: int = 0
    total_keyword_rows: int = 0
    unique_keywords: int = 0
    top_corpus_keywords: list[dict] = field(default_factory=list)
    page_keywords: list[dict] = field(default_factory=list)
    topic_groups: list[dict] = field(default_factory=list)


def analyze_and_save_text_mining(
    crawl_run: CrawlRun,
    top_k_per_page: int = 15,
) -> TextMiningSummary:
    """Clean, tokenize, compute TF-IDF across a CrawlRun, and save to text_mining_results."""
    pages = list(WebPage.objects.filter(crawl_run=crawl_run).order_by('id'))
    if not pages:
        return TextMiningSummary(
            crawl_run_id=crawl_run.id,
            pages_analyzed=0,
            keywords_saved=0,
            top_k_per_page=top_k_per_page,
        )

    # Collapse identical content_hash pages before TF-IDF, then copy keywords to duplicates.
    unique_docs: list[tuple[int, str]] = []
    hash_to_rep_id: dict[str, int] = {}
    page_to_rep_id: dict[int, int] = {}
    for page in pages:
        doc_text = f"{page.title or ''} {page.content or ''}".strip()
        chash = (getattr(page, 'content_hash', '') or '').strip() or compute_content_hash(page.content or '')
        if chash:
            if chash not in hash_to_rep_id:
                hash_to_rep_id[chash] = page.id
                unique_docs.append((page.id, doc_text))
            page_to_rep_id[page.id] = hash_to_rep_id[chash]
        else:
            unique_docs.append((page.id, doc_text))
            page_to_rep_id[page.id] = page.id

    tfidf_by_rep = compute_corpus_tfidf(unique_docs, top_k_per_page=top_k_per_page)
    page_ids = [page.id for page in pages]

    records: list[TextMiningResult] = []
    for page in pages:
        rep_id = page_to_rep_id.get(page.id, page.id)
        for item in tfidf_by_rep.get(rep_id, []):
            records.append(
                TextMiningResult(
                    page=page,
                    keyword=item.keyword[:255],
                    term_frequency=Decimal(f"{item.term_frequency:.6f}"),
                    tfidf_score=Decimal(f"{item.tfidf_score:.10f}"),
                )
            )

    with transaction.atomic():
        TextMiningResult.objects.filter(page_id__in=page_ids).delete()
        if records:
            TextMiningResult.objects.bulk_create(records, batch_size=500)

    return TextMiningSummary(
        crawl_run_id=crawl_run.id,
        pages_analyzed=len(pages),
        keywords_saved=len(records),
        top_k_per_page=top_k_per_page,
    )


def get_crawl_text_report(
    crawl_run: CrawlRun,
    include_page_keywords: bool = True,
    include_topic_groups: bool | None = None,
) -> TextMiningReport:
    """Aggregate stored TextMiningResult rows for reporting and Chart.js visualizations."""
    qs = TextMiningResult.objects.filter(page__crawl_run=crawl_run).select_related('page')
    total_rows = qs.count()
    if total_rows == 0:
        return TextMiningReport(crawl_run_id=crawl_run.id)

    pages_analyzed = qs.values('page_id').distinct().count()
    unique_keywords = qs.values('keyword').distinct().count()

    corpus_agg = list(
        qs.values('keyword')
        .annotate(
            page_count=Count('page_id', distinct=True),
            max_tfidf=Max('tfidf_score'),
            avg_tfidf=Avg('tfidf_score'),
        )
        .order_by('-max_tfidf', '-page_count', 'keyword')[:20]
    )
    top_corpus_keywords = [
        {
            'keyword': row['keyword'],
            'page_count': int(row['page_count']),
            'max_tfidf': round(float(row['max_tfidf']), 6),
            'avg_tfidf': round(float(row['avg_tfidf']), 6),
        }
        for row in corpus_agg
    ]

    if include_topic_groups is None:
        include_topic_groups = include_page_keywords

    if not include_page_keywords and not include_topic_groups:
        return TextMiningReport(
            crawl_run_id=crawl_run.id,
            pages_analyzed=pages_analyzed,
            total_keyword_rows=total_rows,
            unique_keywords=unique_keywords,
            top_corpus_keywords=top_corpus_keywords,
            page_keywords=[],
        )

    pages = list(
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url', 'crawl_depth')
        .order_by('crawl_depth', 'id')
    )
    results_by_page: dict[int, list[dict]] = {p.id: [] for p in pages}
    for res in qs.order_by('-tfidf_score', 'keyword').values('page_id', 'keyword', 'term_frequency', 'tfidf_score'):
        bucket = results_by_page.setdefault(res['page_id'], [])
        if len(bucket) < 8:
            bucket.append(res)

    page_keywords = []
    if include_page_keywords:
        label_map = build_page_label_map(pages)
        for page in pages:
            kws = results_by_page.get(page.id, [])
            page_keywords.append(
                {
                    'page': page,
                    'display_label': label_map.get(page.id, page.canonical_url),
                    'token_count': 0,
                    'keywords': [
                        {
                            'keyword': k['keyword'],
                            'tf': round(float(k['term_frequency']), 4),
                            'tfidf': round(float(k['tfidf_score']), 4),
                        }
                        for k in kws
                    ],
                }
            )

    # Group pages by top-level URL section and relate topics to PageRank & Usage
    pr_map = dict(
        PageRankResult.objects.filter(crawl_run=crawl_run).values_list('page_id', 'pagerank_score')
    )
    visit_map = dict(
        UsageEvent.objects.filter(session__crawl_run=crawl_run, page__isnull=False)
        .values_list('page_id')
        .annotate(cnt=Count('id'))
    )
    group_buckets: dict[str, dict] = {}
    for page in pages:
        path = (urlparse(page.canonical_url).path or '/').strip('/')
        section = f"/{path.split('/')[0]}" if path else '/'
        bucket = group_buckets.setdefault(
            section,
            {'section': section, 'page_count': 0, 'pr_sum': 0.0, 'visits': 0, 'kw_scores': {}},
        )
        bucket['page_count'] += 1
        bucket['pr_sum'] += float(pr_map.get(page.id) or 0.0)
        bucket['visits'] += int(visit_map.get(page.id) or 0)
        for k in results_by_page.get(page.id, []):
            kw = k['keyword']
            bucket['kw_scores'][kw] = max(bucket['kw_scores'].get(kw, 0.0), float(k['tfidf_score']))

    sorted_buckets = sorted(group_buckets.values(), key=lambda b: (-b['page_count'], -b['pr_sum']))
    top_buckets = sorted_buckets[:MAX_TOPIC_GROUPS]
    overflow_buckets = sorted_buckets[MAX_TOPIC_GROUPS:]

    topic_groups = []
    for bucket in top_buckets:
        top_kws = [
            kw for kw, _ in sorted(bucket['kw_scores'].items(), key=lambda item: -item[1])[:5]
        ]
        topic_groups.append(
            {
                'section': bucket['section'],
                'page_count': bucket['page_count'],
                'avg_pagerank': round(bucket['pr_sum'] / bucket['page_count'], 6) if bucket['page_count'] else 0.0,
                'total_visits': bucket['visits'],
                'top_keywords': top_kws,
            }
        )

    if overflow_buckets:
        other_pages = sum(b['page_count'] for b in overflow_buckets)
        other_pr = sum(b['pr_sum'] for b in overflow_buckets)
        other_visits = sum(b['visits'] for b in overflow_buckets)
        other_kw_scores: dict[str, float] = {}
        for b in overflow_buckets:
            for kw, score in b['kw_scores'].items():
                other_kw_scores[kw] = max(other_kw_scores.get(kw, 0.0), score)
        topic_groups.append(
            {
                'section': f"(other {len(overflow_buckets)} sections)",
                'page_count': other_pages,
                'avg_pagerank': round(other_pr / other_pages, 6) if other_pages else 0.0,
                'total_visits': other_visits,
                'top_keywords': [
                    kw for kw, _ in sorted(other_kw_scores.items(), key=lambda item: -item[1])[:5]
                ],
            }
        )

    return TextMiningReport(
        crawl_run_id=crawl_run.id,
        pages_analyzed=pages_analyzed,
        total_keyword_rows=total_rows,
        unique_keywords=unique_keywords,
        top_corpus_keywords=top_corpus_keywords,
        page_keywords=page_keywords,
        topic_groups=topic_groups,
    )
