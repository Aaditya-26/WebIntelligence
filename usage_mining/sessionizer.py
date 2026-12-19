from dataclasses import dataclass
from datetime import timedelta
import json
import random

from django.db import transaction
from django.utils import timezone
import pandas as pd

from crawler_engine.url_utils import is_same_host, normalize_url
from pages.models import PageLink, WebPage
from pages.utils import extract_url_path
from websites.models import CrawlRun

from .models import UsageEvent, UsageSession


MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_UPLOAD_ROWS = 10000
SESSION_TIMEOUT_MIN = 5
SESSION_TIMEOUT_MAX = 120
SESSION_TIMEOUT_DEFAULT = 30


@dataclass
class SessionizationSummary:
    crawl_run_id: int
    events_ingested: int
    sessions_created: int
    timeout_minutes: int


def sessionize_events_dataframe(
    events_df: pd.DataFrame,
    timeout_minutes: int = 30,
) -> pd.DataFrame:
    """Group raw clickstream events into sessions using an inactivity timeout threshold."""
    if events_df.empty:
        return events_df.copy()

    df = events_df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'], utc=True)
    df = df.sort_values(['visitor_pseudonym', 'timestamp']).reset_index(drop=True)

    time_diff = df.groupby('visitor_pseudonym')['timestamp'].diff()
    new_session = time_diff.isna() | (time_diff > pd.Timedelta(minutes=timeout_minutes))
    df['session_seq'] = new_session.groupby(df['visitor_pseudonym']).cumsum()
    df['session_key'] = df['visitor_pseudonym'].astype(str) + '#' + df['session_seq'].astype(str)
    return df


def _resolve_page_for_url(
    raw_url: str,
    crawl_run: CrawlRun,
    pages_by_url: dict[str, WebPage],
    pages_by_path: dict[str, WebPage],
) -> tuple[str, WebPage | None]:
    """Resolve both full URLs and relative paths from access logs to a crawled WebPage."""
    base_url = crawl_run.website.start_url
    canonical = normalize_url(raw_url, base_url=base_url) or raw_url
    page = pages_by_url.get(canonical)
    if page is not None:
        return canonical, page

    if is_same_host(canonical, crawl_run.website.allowed_host):
        path = extract_url_path(canonical)
        page = pages_by_path.get(path) or pages_by_path.get(path.rstrip('/') or '/')
        if page is not None:
            return page.canonical_url, page

    return canonical, None


def sessionize_and_save(
    crawl_run: CrawlRun,
    raw_events: list[dict],
    timeout_minutes: int = 30,
    is_synthetic: bool = True,
    replace_existing: bool = True,
    replace_synthetic_only: bool = False,
) -> SessionizationSummary:
    """Sessionize raw visitor events with Pandas and persist UsageSession/UsageEvent rows."""
    if not raw_events:
        return SessionizationSummary(
            crawl_run_id=crawl_run.id,
            events_ingested=0,
            sessions_created=0,
            timeout_minutes=timeout_minutes,
        )

    events_df = pd.DataFrame(raw_events)
    sessionized_df = sessionize_events_dataframe(events_df, timeout_minutes=timeout_minutes)

    pages = list(WebPage.objects.filter(crawl_run=crawl_run))
    pages_by_url = {page.canonical_url: page for page in pages}
    pages_by_path: dict[str, WebPage] = {}
    for page in pages:
        path = extract_url_path(page.canonical_url)
        pages_by_path.setdefault(path, page)
        pages_by_path.setdefault(path.rstrip('/') or '/', page)

    with transaction.atomic():
        if replace_existing:
            UsageSession.objects.filter(crawl_run=crawl_run).delete()
        elif replace_synthetic_only:
            UsageSession.objects.filter(crawl_run=crawl_run, is_synthetic=True).delete()

        sessions_to_create: list[UsageSession] = []
        grouped_rows: list[tuple[str, pd.DataFrame]] = []

        for session_key, group in sessionized_df.groupby('session_key', sort=False):
            grouped_rows.append((session_key, group))
            sessions_to_create.append(
                UsageSession(
                    crawl_run=crawl_run,
                    visitor_pseudonym=str(group['visitor_pseudonym'].iloc[0])[:100],
                    start_time=group['timestamp'].iloc[0].to_pydatetime(),
                    end_time=group['timestamp'].iloc[-1].to_pydatetime(),
                    is_synthetic=is_synthetic,
                )
            )

        UsageSession.objects.bulk_create(sessions_to_create)
        created_sessions = list(
            UsageSession.objects.filter(crawl_run=crawl_run).order_by('id')
        )
        created_sessions = created_sessions[-len(grouped_rows):]

        events_to_create: list[UsageEvent] = []
        for session_obj, (_, group) in zip(created_sessions, grouped_rows):
            for row in group.itertuples(index=False):
                raw_url = str(row.page_url)
                resolved_url, matched_page = _resolve_page_for_url(
                    raw_url,
                    crawl_run,
                    pages_by_url,
                    pages_by_path,
                )
                events_to_create.append(
                    UsageEvent(
                        session=session_obj,
                        page=matched_page,
                        page_url=resolved_url,
                        referrer=str(getattr(row, 'referrer', '') or ''),
                        timestamp=row.timestamp.to_pydatetime(),
                    )
                )

        if events_to_create:
            UsageEvent.objects.bulk_create(events_to_create)

    return SessionizationSummary(
        crawl_run_id=crawl_run.id,
        events_ingested=len(events_to_create),
        sessions_created=len(created_sessions),
        timeout_minutes=timeout_minutes,
    )


def generate_synthetic_events(
    crawl_run: CrawlRun,
    num_visitors: int = 25,
    seed: int = 42,
) -> list[dict]:
    """Generate realistic synthetic clickstream events walking the crawled internal link graph."""
    pages = list(WebPage.objects.filter(crawl_run=crawl_run).order_by('crawl_depth', 'id'))
    if not pages:
        return []

    rng = random.Random(seed)
    page_by_id = {page.id: page for page in pages}

    adjacency: dict[int, list[WebPage]] = {page.id: [] for page in pages}
    internal_links = PageLink.objects.filter(
        crawl_run=crawl_run,
        is_internal=True,
        target_page__isnull=False,
    ).values_list('source_page_id', 'target_page_id')

    for src_id, dst_id in internal_links:
        if src_id in adjacency and dst_id in page_by_id and src_id != dst_id:
            adjacency[src_id].append(page_by_id[dst_id])

    entry_candidates = [p for p in pages if p.crawl_depth <= 1] or pages
    base_time = timezone.now() - timedelta(days=2)
    raw_events: list[dict] = []

    for visitor_idx in range(1, max(1, num_visitors) + 1):
        visitor_id = f"visitor_{visitor_idx:03d}"
        visit_count = 2 if rng.random() < 0.35 else 1
        current_time = base_time + timedelta(
            hours=rng.randint(0, 36),
            minutes=rng.randint(0, 59),
        )

        for visit_num in range(visit_count):
            if visit_num > 0:
                current_time += timedelta(minutes=rng.randint(45, 240))

            current_page = pages[0] if rng.random() < 0.6 else rng.choice(entry_candidates)
            referrer = 'https://search.example.com/' if rng.random() < 0.7 else ''
            steps = rng.randint(1, 6)

            for step_idx in range(steps):
                raw_events.append(
                    {
                        'visitor_pseudonym': visitor_id,
                        'page_url': current_page.canonical_url,
                        'referrer': referrer,
                        'timestamp': current_time,
                    }
                )
                neighbors = adjacency.get(current_page.id) or []
                if not neighbors or step_idx == steps - 1:
                    break
                next_page = rng.choice(neighbors)
                referrer = current_page.canonical_url
                current_page = next_page
                current_time += timedelta(seconds=rng.randint(25, 240))

    return raw_events


def generate_and_sessionize_clickstream(
    crawl_run: CrawlRun,
    num_visitors: int = 25,
    timeout_minutes: int = 30,
    seed: int = 42,
) -> SessionizationSummary:
    """Generate synthetic clickstream data and persist sessions without deleting real logs."""
    raw_events = generate_synthetic_events(crawl_run, num_visitors=num_visitors, seed=seed)
    return sessionize_and_save(
        crawl_run,
        raw_events,
        timeout_minutes=timeout_minutes,
        is_synthetic=True,
        replace_existing=False,
        replace_synthetic_only=True,
    )


def parse_uploaded_clickstream(uploaded_file) -> list[dict]:
    """Parse an uploaded CSV or JSON clickstream file with size and row caps."""
    file_size = getattr(uploaded_file, 'size', None)
    if file_size is not None and file_size > MAX_UPLOAD_BYTES:
        raise ValueError(f"Uploaded file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.")

    filename = (getattr(uploaded_file, 'name', '') or '').lower()
    if filename.endswith('.json'):
        raw_bytes = uploaded_file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise ValueError(f"Uploaded file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.")
        payload = json.loads(raw_bytes.decode('utf-8'))
        if not isinstance(payload, list) or not payload:
            raise ValueError("JSON file must contain a non-empty list of clickstream event objects.")
        if len(payload) > MAX_UPLOAD_ROWS:
            raise ValueError(f"Uploaded file exceeds {MAX_UPLOAD_ROWS} event row limit.")
        df = pd.DataFrame(payload)
    elif filename.endswith('.csv'):
        df = pd.read_csv(uploaded_file, nrows=MAX_UPLOAD_ROWS + 1)
        if df.empty:
            raise ValueError("Uploaded CSV file contains no rows.")
        if len(df) > MAX_UPLOAD_ROWS:
            raise ValueError(f"Uploaded CSV exceeds {MAX_UPLOAD_ROWS} event row limit.")
    else:
        raise ValueError("Unsupported file format. Upload a .csv or .json file.")

    df.columns = [str(col).strip().lower() for col in df.columns]
    if 'visitor_id' in df.columns and 'visitor_pseudonym' not in df.columns:
        df = df.rename(columns={'visitor_id': 'visitor_pseudonym'})
    if 'url' in df.columns and 'page_url' not in df.columns:
        df = df.rename(columns={'url': 'page_url'})

    required = {'visitor_pseudonym', 'page_url', 'timestamp'}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required column(s): {', '.join(sorted(missing))}. "
            "Required: visitor_pseudonym, page_url, timestamp (optional: referrer)."
        )

    if 'referrer' not in df.columns:
        df['referrer'] = ''
    df['referrer'] = df['referrer'].fillna('').astype(str)
    df['visitor_pseudonym'] = df['visitor_pseudonym'].astype(str).str.strip()
    df['page_url'] = df['page_url'].astype(str).str.strip()
    df['timestamp'] = pd.to_datetime(df['timestamp'], utc=True, errors='coerce')
    df = df.dropna(subset=['timestamp'])
    df = df[(df['visitor_pseudonym'] != '') & (df['page_url'] != '')]

    if df.empty:
        raise ValueError("No valid clickstream events with parseable timestamps were found.")

    return df[['visitor_pseudonym', 'page_url', 'referrer', 'timestamp']].to_dict(orient='records')
