from urllib.parse import urlparse, urlunparse
from urllib.robotparser import RobotFileParser

from django.conf import settings


DEFAULT_USER_AGENT = 'WebIntelligencePlatformBot/1.0'
MAX_CRAWL_DELAY_SECONDS = 10.0


class RobotsChecker:
    """Fetches, parses, and caches robots.txt rules per host (RFC 9309)."""

    def __init__(self, fetcher, user_agent: str = DEFAULT_USER_AGENT, analysis_mode: str = 'public'):
        self.fetcher = fetcher
        self.user_agent = user_agent
        self.analysis_mode = analysis_mode
        self._parsers: dict[tuple[str, str], RobotFileParser | None] = {}
        self.errors: list[str] = []

    def _robots_url(self, target_url: str) -> str:
        parsed = urlparse(target_url)
        use_demo = self.analysis_mode == 'demo' and getattr(settings, 'ALLOW_DEMO_MODE', False)
        robots_path = '/demo/robots.txt' if use_demo else '/robots.txt'
        return urlunparse((parsed.scheme, parsed.netloc, robots_path, '', '', ''))

    def _get_parser(self, target_url: str) -> RobotFileParser | None:
        parsed = urlparse(target_url)
        key = (parsed.scheme, parsed.netloc)
        if key in self._parsers:
            return self._parsers[key]

        robots_url = self._robots_url(target_url)
        parser = RobotFileParser()
        parser.set_url(robots_url)

        try:
            response = self.fetcher(robots_url)
            status_code = getattr(response, 'status_code', 404)
            if status_code in (401, 403):
                parser.disallow_all = True
                self.errors.append(f"{robots_url}: HTTP {status_code} (disallow all)")
            elif status_code >= 500:
                parser.disallow_all = True
                self.errors.append(f"{robots_url}: HTTP {status_code} server error (disallow all)")
            elif status_code >= 400:
                parser.allow_all = True
            else:
                text = getattr(response, 'text', '')
                parser.parse(text.splitlines())
        except Exception as exc:
            parser.disallow_all = True
            self.errors.append(f"{robots_url}: fetch error ({exc}) (disallow all)")

        self._parsers[key] = parser
        return parser

    def can_fetch(self, target_url: str) -> bool:
        """Return True if the crawler user-agent is permitted to fetch target_url."""
        parser = self._get_parser(target_url)
        if parser is None:
            return True
        return parser.can_fetch(self.user_agent, target_url)

    def get_crawl_delay(self, target_url: str) -> float:
        """Return Crawl-delay for our user-agent (capped at 10s, or 0.0 if unset)."""
        parser = self._get_parser(target_url)
        if parser is None:
            return 0.0
        try:
            delay = parser.crawl_delay(self.user_agent)
        except Exception:
            delay = None
        if delay is None:
            return 0.0
        return min(max(float(delay), 0.0), MAX_CRAWL_DELAY_SECONDS)
