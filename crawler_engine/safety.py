import ipaddress
import socket
from urllib.parse import urlparse

from .url_utils import extract_hostname, is_same_host, normalize_url


MAX_PAGES_LIMIT = 100
MAX_DEPTH_LIMIT = 3
DEMO_ALLOWED_HOSTS = {'127.0.0.1', 'localhost', 'testserver'}
BLOCKED_HOSTNAMES = {'localhost', 'localhost.localdomain'}


class CrawlSafetyError(ValueError):
    """Raised when a target URL or crawl setting violates safety rules."""


def is_private_or_reserved_ip(ip_str: str) -> bool:
    """Return True if the IP address is loopback, private, link-local, or reserved."""
    ip_obj = ipaddress.ip_address(ip_str)
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _ensure_public_host_safe(hostname: str) -> None:
    """Verify a public hostname does not resolve to localhost or private IP space."""
    lowered = hostname.lower()
    if lowered in BLOCKED_HOSTNAMES or lowered.endswith('.local') or lowered.endswith('.internal'):
        raise CrawlSafetyError(f"Host '{hostname}' is not permitted in public analysis mode.")

    # Check literal IP addresses before DNS lookup.
    try:
        if is_private_or_reserved_ip(lowered):
            raise CrawlSafetyError(f"Private or loopback IP '{hostname}' is blocked in public mode.")
        return
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(lowered, None)
    except socket.gaierror as exc:
        raise CrawlSafetyError(f"Unable to resolve hostname '{hostname}'.") from exc

    for _, _, _, _, sockaddr in addr_info:
        ip_str = sockaddr[0]
        if is_private_or_reserved_ip(ip_str):
            raise CrawlSafetyError(
                f"Hostname '{hostname}' resolves to a restricted internal IP address ({ip_str})."
            )


def validate_url_for_mode(
    url: str,
    analysis_mode: str,
    allowed_host: str | None = None,
    check_dns: bool = True,
) -> str:
    """Normalize and validate a URL against mode-specific scope and SSRF protections."""
    normalized = normalize_url(url)
    if not normalized:
        raise CrawlSafetyError("URL must be a valid HTTP or HTTPS address.")

    parsed = urlparse(normalized)
    hostname = extract_hostname(normalized)
    if not hostname:
        raise CrawlSafetyError("URL must include a valid hostname.")

    if allowed_host and not is_same_host(normalized, allowed_host):
        raise CrawlSafetyError(f"URL host '{hostname}' is outside allowed host '{allowed_host}'.")

    from django.conf import settings
    effective_mode = analysis_mode
    if analysis_mode == 'demo' and not getattr(settings, 'ALLOW_DEMO_MODE', False):
        effective_mode = 'public'

    if effective_mode == 'demo':
        if hostname not in DEMO_ALLOWED_HOSTS:
            raise CrawlSafetyError(
                "Demo mode only permits crawling the local educational website (/demo/)."
            )
        if not (parsed.path == '/demo' or parsed.path.startswith('/demo/')):
            raise CrawlSafetyError(
                "Demo mode URLs must stay within the /demo/ path prefix."
            )
        return normalized

    if effective_mode == 'public':
        if check_dns:
            _ensure_public_host_safe(hostname)
        else:
            if hostname in BLOCKED_HOSTNAMES or hostname.endswith('.local'):
                raise CrawlSafetyError(f"Host '{hostname}' is not permitted in public mode.")
        return normalized

    raise CrawlSafetyError(f"Unsupported analysis mode: {analysis_mode}")


def clamp_crawl_limits(max_pages: int, max_depth: int) -> tuple[int, int]:
    """Enforce safe upper and lower bounds on BFS crawl limits."""
    safe_pages = max(1, min(int(max_pages), MAX_PAGES_LIMIT))
    safe_depth = max(0, min(int(max_depth), MAX_DEPTH_LIMIT))
    return safe_pages, safe_depth
