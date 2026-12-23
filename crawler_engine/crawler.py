from collections import deque
from dataclasses import dataclass, field
import time
from types import SimpleNamespace
from urllib.parse import urlparse

from django.db import transaction
from django.utils import timezone
import requests

from pages.models import PageLink, WebPage, compute_content_hash, compute_url_hash
from websites.models import CrawlRun

from .parser import parse_html
from .robots import DEFAULT_USER_AGENT, RobotsChecker
from .safety import CrawlSafetyError, clamp_crawl_limits, validate_url_for_mode
from .url_utils import is_same_host, normalize_url


MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB cap per fetched page
REDIRECT_STATUS_CODES = {301, 302, 303, 307, 308}


@dataclass
class CrawlSummary:
    crawl_run_id: int
    status: str
    pages_crawled: int
    links_recorded: int
    skipped_robots: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class WebCrawler:
    """Breadth-First Search web crawler with scope, robots.txt, and transactional MySQL persistence."""

    def __init__(
        self,
        crawl_run: CrawlRun,
        fetcher=None,
        delay_seconds: float | None = None,
        timeout: int = 10,
        check_dns: bool = True,
        skip_query_urls: bool | None = None,
    ):
        self.crawl_run = crawl_run
        self.website = crawl_run.website
        self.timeout = timeout
        self.check_dns = check_dns
        self.skip_query_urls = crawl_run.skip_query_urls if skip_query_urls is None else skip_query_urls
        from django.conf import settings
        self._demo_enabled = self.website.analysis_mode == 'demo' and getattr(settings, 'ALLOW_DEMO_MODE', False)
        if delay_seconds is None:
            self.delay_seconds = 0.02 if self._demo_enabled else 0.2
        else:
            self.delay_seconds = delay_seconds

        self._last_redirect_hops: list[str] = []
        if fetcher is None:
            self._session = requests.Session()
            self._session.headers.update({'User-Agent': DEFAULT_USER_AGENT})
            self._raw_fetcher = self._stream_limited_get
        else:
            self._session = None
            self._raw_fetcher = fetcher
        self.fetcher = self._fetch_with_redirect_validation

    def _stream_limited_get(self, url: str):
        """Perform an HTTP GET without auto-redirects and enforce MAX_RESPONSE_BYTES."""
        resp = self._session.get(url, timeout=self.timeout, allow_redirects=False, stream=True)
        try:
            if resp.status_code in REDIRECT_STATUS_CODES and (resp.headers.get('Location') or resp.headers.get('location')):
                return SimpleNamespace(
                    status_code=resp.status_code,
                    url=resp.url,
                    headers=resp.headers,
                    text='',
                )

            content_type = (resp.headers.get('Content-Type') or resp.headers.get('content-type') or '').lower()
            if content_type and 'html' not in content_type and 'xhtml' not in content_type:
                return SimpleNamespace(
                    status_code=resp.status_code,
                    url=resp.url,
                    headers=resp.headers,
                    text='',
                )

            try:
                content_length = resp.headers.get('Content-Length')
                if content_length and int(content_length) > MAX_RESPONSE_BYTES:
                    raise CrawlSafetyError(
                        f"Response Content-Length ({content_length} bytes) exceeds {MAX_RESPONSE_BYTES} byte limit."
                    )
            except ValueError:
                pass

            chunks = []
            total_bytes = 0
            for chunk in resp.iter_content(chunk_size=16384):
                if not chunk:
                    continue
                total_bytes += len(chunk)
                if total_bytes > MAX_RESPONSE_BYTES:
                    raise CrawlSafetyError(
                        f"Response body exceeded {MAX_RESPONSE_BYTES} byte limit."
                    )
                chunks.append(chunk)
            encoding = resp.encoding or 'utf-8'
            text = b''.join(chunks).decode(encoding, errors='replace')
            return SimpleNamespace(
                status_code=resp.status_code,
                url=resp.url,
                headers=resp.headers,
                text=text,
            )
        finally:
            resp.close()

    def _fetch_with_redirect_validation(self, url: str):
        """Fetch a URL while validating every HTTP redirect hop before requesting it."""
        current = url
        hops: list[str] = []
        for _ in range(MAX_REDIRECTS + 1):
            hops.append(current)
            response = self._raw_fetcher(current)
            status_code = getattr(response, 'status_code', 0)
            headers = getattr(response, 'headers', {}) or {}
            location = headers.get('Location') or headers.get('location')

            if status_code in REDIRECT_STATUS_CODES and location:
                next_url = normalize_url(location, base_url=current)
                if not next_url:
                    raise CrawlSafetyError(f"Blocked invalid redirect target '{location}'.")
                next_url = validate_url_for_mode(
                    next_url,
                    self.website.analysis_mode,
                    allowed_host=self.website.allowed_host,
                    check_dns=self.check_dns,
                )
                current = next_url
                continue

            self._last_redirect_hops = hops
            return response

        raise requests.TooManyRedirects(f"Exceeded {MAX_REDIRECTS} redirects for {url}.")

    def _is_internal_link(self, target_url: str) -> bool:
        if not is_same_host(target_url, self.website.allowed_host):
            return False
        if self._demo_enabled:
            path = urlparse(target_url).path
            return path == '/demo' or path.startswith('/demo/')
        return True

    @staticmethod
    def _canonical_dedup_key(url: str) -> str:
        """Strip leading www. from hostname so apex and www URLs deduplicate together."""
        parsed = urlparse(url)
        host = (parsed.hostname or '').lower()
        if host.startswith('www.'):
            host = host[4:]
        port = f":{parsed.port}" if parsed.port else ''
        return parsed._replace(netloc=f"{host}{port}").geturl()

    @staticmethod
    def _is_crawl_trap(url: str) -> bool:
        """Return True for query-string filter URLs (while allowing clean /search/ roots)."""
        return bool(urlparse(url).query)

    def execute(self) -> CrawlSummary:
        self.crawl_run.status = 'running'
        self.crawl_run.started_at = timezone.now()
        self.crawl_run.completed_at = None
        self.crawl_run.pages_crawled = 0
        self.crawl_run.save(update_fields=['status', 'started_at', 'completed_at', 'pages_crawled'])

        skipped_robots: list[str] = []
        errors: list[str] = []
        crawled_pages_data: list[dict] = []
        collected_links: list[tuple[str, str, str, bool]] = []
        redirect_aliases: dict[str, str] = {}

        try:
            start_url = validate_url_for_mode(
                self.website.start_url,
                self.website.analysis_mode,
                allowed_host=self.website.allowed_host,
                check_dns=self.check_dns,
            )
            max_pages, max_depth = clamp_crawl_limits(
                self.crawl_run.max_pages,
                self.crawl_run.max_depth,
            )

            robots_checker = RobotsChecker(
                fetcher=self.fetcher,
                analysis_mode=self.website.analysis_mode,
            )

            queue: deque[tuple[str, int]] = deque([(start_url, 0)])
            seen_urls: set[str] = {self._canonical_dedup_key(start_url)}
            saved_canonical_urls: set[str] = set()

            while queue and len(crawled_pages_data) < max_pages:
                current_url, depth = queue.popleft()

                if not robots_checker.can_fetch(current_url):
                    skipped_robots.append(current_url)
                    continue

                if crawled_pages_data:
                    effective_delay = max(self.delay_seconds, robots_checker.get_crawl_delay(current_url))
                    if effective_delay > 0:
                        time.sleep(effective_delay)

                self._last_redirect_hops = []
                try:
                    response = self.fetcher(current_url)
                except CrawlSafetyError as exc:
                    errors.append(f"{current_url}: blocked ({exc})")
                    continue
                except requests.RequestException as exc:
                    errors.append(f"{current_url}: request error ({exc})")
                    continue
                except Exception as exc:
                    errors.append(f"{current_url}: unexpected error ({exc})")
                    continue

                status_code = getattr(response, 'status_code', 0)
                final_url = normalize_url(getattr(response, 'url', current_url)) or current_url

                try:
                    final_url = validate_url_for_mode(
                        final_url,
                        self.website.analysis_mode,
                        allowed_host=self.website.allowed_host,
                        check_dns=self.check_dns,
                    )
                except CrawlSafetyError as exc:
                    errors.append(f"{current_url}: blocked redirect ({exc})")
                    continue

                for hop_url in self._last_redirect_hops:
                    redirect_aliases[hop_url] = final_url
                redirect_aliases[current_url] = final_url

                dedup_key = self._canonical_dedup_key(final_url)
                if dedup_key in saved_canonical_urls:
                    continue

                if status_code in (403, 404, 429) or status_code >= 400 or status_code < 200:
                    errors.append(f"{final_url}: HTTP {status_code}")
                    continue

                headers = getattr(response, 'headers', {}) or {}
                content_type = (headers.get('Content-Type') or headers.get('content-type') or 'text/html').lower()
                if 'html' not in content_type and 'xhtml' not in content_type:
                    errors.append(f"{final_url}: skipped non-HTML content ({content_type})")
                    continue

                parsed = parse_html(getattr(response, 'text', ''), final_url)
                saved_canonical_urls.add(dedup_key)
                crawled_pages_data.append(
                    {
                        'url': current_url,
                        'canonical_url': final_url,
                        'url_hash': compute_url_hash(final_url),
                        'title': parsed.title,
                        'content': parsed.content,
                        'content_hash': compute_content_hash(parsed.content),
                        'crawl_depth': depth,
                        'status_code': status_code,
                    }
                )
                if len(crawled_pages_data) % 10 == 0:
                    CrawlRun.objects.filter(pk=self.crawl_run.pk).update(pages_crawled=len(crawled_pages_data))

                for target_url, anchor_text in parsed.links:
                    is_internal = self._is_internal_link(target_url)
                    collected_links.append((final_url, target_url, anchor_text, is_internal))

                    target_key = self._canonical_dedup_key(target_url)
                    if is_internal and depth < max_depth and target_key not in seen_urls:
                        if self.skip_query_urls and self._is_crawl_trap(target_url):
                            continue
                        seen_urls.add(target_key)
                        queue.append((target_url, depth + 1))

            with transaction.atomic():
                # Clear prior rows if a crawl run is ever re-executed.
                WebPage.objects.filter(crawl_run=self.crawl_run).delete()

                page_objects = [
                    WebPage(crawl_run=self.crawl_run, **data)
                    for data in crawled_pages_data
                ]
                WebPage.objects.bulk_create(page_objects, batch_size=500)
                # Re-query so every WebPage has its MySQL primary key populated for PageLink FKs.
                created_pages = list(WebPage.objects.filter(crawl_run=self.crawl_run))
                url_to_page = {}
                for page in created_pages:
                    url_to_page[page.canonical_url] = page
                    url_to_page.setdefault(self._canonical_dedup_key(page.canonical_url), page)

                link_objects = []
                for source_url, target_url, anchor_text, is_internal in collected_links:
                    source_page = url_to_page.get(source_url) or url_to_page.get(self._canonical_dedup_key(source_url))
                    if source_page is None:
                        continue
                    resolved_target = redirect_aliases.get(target_url, target_url)
                    target_page = (
                        url_to_page.get(resolved_target) or url_to_page.get(self._canonical_dedup_key(resolved_target))
                        if is_internal else None
                    )
                    link_objects.append(
                        PageLink(
                            crawl_run=self.crawl_run,
                            source_page=source_page,
                            target_page=target_page,
                            target_url=target_url,
                            anchor_text=anchor_text,
                            is_internal=is_internal,
                        )
                    )

                if link_objects:
                    PageLink.objects.bulk_create(link_objects, batch_size=500)

                all_errors = list(robots_checker.errors) + list(errors)
                log_lines = [f"robots.txt skipped: {u}" for u in skipped_robots] + all_errors
                final_status = 'failed' if (len(created_pages) == 0 and (all_errors or skipped_robots)) else 'completed'
                self.crawl_run.pages_crawled = len(created_pages)
                self.crawl_run.status = final_status
                self.crawl_run.completed_at = timezone.now()
                self.crawl_run.error_summary = '\n'.join(log_lines[:100])
                self.crawl_run.save(update_fields=['pages_crawled', 'status', 'completed_at', 'error_summary'])

            return CrawlSummary(
                crawl_run_id=self.crawl_run.id,
                status=final_status,
                pages_crawled=len(created_pages),
                links_recorded=len(link_objects),
                skipped_robots=skipped_robots,
                errors=all_errors,
            )

        except Exception as exc:
            errors.append(str(exc))
            log_lines = [f"robots.txt skipped: {u}" for u in skipped_robots] + list(errors)
            self.crawl_run.status = 'failed'
            self.crawl_run.completed_at = timezone.now()
            self.crawl_run.error_summary = '\n'.join(log_lines[:100])
            self.crawl_run.save(update_fields=['status', 'completed_at', 'error_summary'])
            return CrawlSummary(
                crawl_run_id=self.crawl_run.id,
                status='failed',
                pages_crawled=0,
                links_recorded=0,
                skipped_robots=skipped_robots,
                errors=errors,
            )
        finally:
            if self._session is not None:
                self._session.close()


def run_crawl(
    crawl_run: CrawlRun,
    fetcher=None,
    delay_seconds: float | None = None,
    timeout: int = 10,
    check_dns: bool = True,
    skip_query_urls: bool | None = None,
) -> CrawlSummary:
    """Convenience entry point to execute a CrawlRun."""
    return WebCrawler(
        crawl_run=crawl_run,
        fetcher=fetcher,
        delay_seconds=delay_seconds,
        timeout=timeout,
        check_dns=check_dns,
        skip_query_urls=skip_query_urls,
    ).execute()
