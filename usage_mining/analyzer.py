from collections import Counter
from dataclasses import dataclass, field

import pandas as pd
from django.conf import settings
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F

from pages.models import WebPage
from pages.utils import build_page_label_map
from websites.models import CrawlRun

from .models import UsageEvent, UsageSession


@dataclass
class UsageReport:
    crawl_run_id: int
    total_sessions: int = 0
    real_sessions_count: int = 0
    synthetic_sessions_count: int = 0
    total_visits: int = 0
    unique_visitors: int = 0
    avg_pages_per_session: float = 0.0
    avg_duration_seconds: float = 0.0
    bounce_rate: float = 0.0
    bounce_count: int = 0
    is_capped: bool = False
    top_pages: list[dict] = field(default_factory=list)
    entry_pages: list[dict] = field(default_factory=list)
    exit_pages: list[dict] = field(default_factory=list)
    top_transitions: list[dict] = field(default_factory=list)
    frequent_sequences: list[dict] = field(default_factory=list)
    recent_sessions: list[dict] = field(default_factory=list)


def analyze_usage(crawl_run: CrawlRun, source_filter: str = 'all') -> UsageReport:
    """Compute KPIs and top pages via SQL aggregates; bound Pandas path analysis to 500 sessions."""
    sessions_qs = UsageSession.objects.filter(crawl_run=crawl_run).order_by('-start_time', '-id')
    events_qs = (
        UsageEvent.objects.filter(session__crawl_run=crawl_run)
        .select_related('session', 'page')
        .order_by('session_id', 'timestamp', 'id')
    )
    if source_filter == 'real':
        sessions_qs = sessions_qs.filter(is_synthetic=False)
        events_qs = events_qs.filter(session__is_synthetic=False)
    elif source_filter == 'synthetic':
        sessions_qs = sessions_qs.filter(is_synthetic=True)
        events_qs = events_qs.filter(session__is_synthetic=True)

    total_sessions = sessions_qs.count()
    total_visits = events_qs.count()
    if total_sessions == 0 or total_visits == 0:
        return UsageReport(crawl_run_id=crawl_run.id)

    synthetic_sessions_count = sessions_qs.filter(is_synthetic=True).count()
    real_sessions_count = total_sessions - synthetic_sessions_count
    unique_visitors = sessions_qs.order_by().values('visitor_pseudonym').distinct().count()
    avg_pages_per_session = round(total_visits / total_sessions, 2)
    bounce_count = events_qs.order_by().values('session_id').annotate(c=Count('id')).filter(c=1).count()
    bounce_rate = round((bounce_count / total_sessions) * 100.0, 1) if total_sessions else 0.0

    avg_dur = sessions_qs.order_by().annotate(
        dur=ExpressionWrapper(F('end_time') - F('start_time'), output_field=DurationField())
    ).aggregate(avg=Avg('dur'))['avg']
    if avg_dur is not None:
        avg_duration_seconds = round(max(0.0, avg_dur.total_seconds()), 1)
    else:
        avg_duration_seconds = 0.0

    pages = list(WebPage.objects.filter(crawl_run=crawl_run).only('id', 'title', 'canonical_url'))
    page_label_map = build_page_label_map(pages)
    url_to_title = {
        p.canonical_url: (page_label_map.get(p.id) or p.title or p.canonical_url)
        for p in pages
    }

    top_pages_rows = list(
        events_qs.order_by()
        .values('page_url')
        .annotate(visits=Count('id'), unique_sessions=Count('session_id', distinct=True))
        .order_by('-visits', '-unique_sessions')[:25]
    )
    top_pages = [
        {
            'page_url': row['page_url'],
            'title': url_to_title.get(row['page_url'], row['page_url']),
            'visits': int(row['visits']),
            'unique_sessions': int(row['unique_sessions']),
        }
        for row in top_pages_rows
    ]

    max_events = int(getattr(settings, 'USAGE_MAX_EVENTS', 200000))
    is_capped = total_visits > max_events

    sessions_rows = list(
        sessions_qs.values('id', 'visitor_pseudonym', 'start_time', 'end_time', 'is_synthetic')[:500]
    )
    recent_session_ids = [r['id'] for r in sessions_rows]
    events_rows = list(
        events_qs.filter(session_id__in=recent_session_ids)
        .values('id', 'session_id', 'page_id', 'page__title', 'page_url', 'referrer', 'timestamp')[:max_events]
    )

    if not sessions_rows or not events_rows:
        return UsageReport(
            crawl_run_id=crawl_run.id,
            total_sessions=total_sessions,
            real_sessions_count=real_sessions_count,
            synthetic_sessions_count=synthetic_sessions_count,
            total_visits=total_visits,
            unique_visitors=unique_visitors,
            avg_pages_per_session=avg_pages_per_session,
            avg_duration_seconds=avg_duration_seconds,
            bounce_rate=bounce_rate,
            bounce_count=bounce_count,
            is_capped=is_capped,
            top_pages=top_pages,
        )

    sessions_df = pd.DataFrame(sessions_rows)
    events_df = pd.DataFrame(events_rows)
    events_df['title'] = events_df.apply(
        lambda row: page_label_map.get(row['page_id']) or row['page__title'] or row['page_url'],
        axis=1,
    )
    for url, title in zip(events_df['page_url'], events_df['title']):
        url_to_title.setdefault(url, title)

    sessions_df['duration_seconds'] = (
        pd.to_datetime(sessions_df['end_time']) - pd.to_datetime(sessions_df['start_time'])
    ).dt.total_seconds().clip(lower=0)

    # Entry and exit pages (first and last event per session within bounded sample)
    sorted_events = events_df.sort_values(['session_id', 'timestamp', 'id'])
    entry_df = sorted_events.groupby('session_id').first()['page_url'].value_counts().head(20)
    exit_df = sorted_events.groupby('session_id').last()['page_url'].value_counts().head(20)

    entry_pages = [
        {'page_url': url, 'title': url_to_title.get(url, url), 'count': int(cnt)}
        for url, cnt in entry_df.items()
    ]
    exit_pages = [
        {'page_url': url, 'title': url_to_title.get(url, url), 'count': int(cnt)}
        for url, cnt in exit_df.items()
    ]

    # Sequential navigation transitions (from_url -> to_url) within each session
    sorted_events['next_url'] = sorted_events.groupby('session_id')['page_url'].shift(-1)
    transitions_df = sorted_events.dropna(subset=['next_url'])
    top_transitions = []
    if not transitions_df.empty:
        trans_counts = (
            transitions_df.groupby(['page_url', 'next_url'], as_index=False)
            .size()
            .rename(columns={'size': 'count'})
            .sort_values('count', ascending=False)
            .head(15)
        )
        top_transitions = [
            {
                'from_url': row.page_url,
                'from_title': url_to_title.get(row.page_url, row.page_url),
                'to_url': row.next_url,
                'to_title': url_to_title.get(row.next_url, row.next_url),
                'count': int(row.count),
            }
            for row in trans_counts.itertuples(index=False)
        ]

    # Recent session paths & frequent 3-page navigation sequences
    events_by_session = sorted_events.groupby('session_id')['title'].apply(list).to_dict()
    seq_counter: Counter[tuple[str, str, str]] = Counter()
    for path_titles in events_by_session.values():
        if len(path_titles) >= 3:
            for idx in range(len(path_titles) - 2):
                seq_counter[(path_titles[idx], path_titles[idx + 1], path_titles[idx + 2])] += 1
    frequent_sequences = [
        {'steps': list(seq), 'count': cnt}
        for seq, cnt in seq_counter.most_common(20)
    ]

    recent_sessions = []
    for row in sessions_df.head(50).itertuples(index=False):
        path_titles = events_by_session.get(row.id, [])
        recent_sessions.append(
            {
                'id': int(row.id),
                'visitor_pseudonym': row.visitor_pseudonym,
                'start_time': row.start_time,
                'duration_seconds': round(float(row.duration_seconds), 1),
                'page_count': len(path_titles),
                'is_synthetic': bool(row.is_synthetic),
                'path': path_titles,
            }
        )

    return UsageReport(
        crawl_run_id=crawl_run.id,
        total_sessions=total_sessions,
        real_sessions_count=real_sessions_count,
        synthetic_sessions_count=synthetic_sessions_count,
        total_visits=total_visits,
        unique_visitors=unique_visitors,
        avg_pages_per_session=avg_pages_per_session,
        avg_duration_seconds=avg_duration_seconds,
        bounce_rate=bounce_rate,
        bounce_count=bounce_count,
        is_capped=is_capped,
        top_pages=top_pages,
        entry_pages=entry_pages,
        exit_pages=exit_pages,
        top_transitions=top_transitions,
        frequent_sequences=frequent_sequences,
        recent_sessions=recent_sessions,
    )
