from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse


IGNORED_SCHEMES = ('mailto:', 'javascript:', 'tel:', 'data:', 'ftp:', '#')


def extract_hostname(url: str) -> str:
    """Return the lowercase hostname (without port) for a URL."""
    parsed = urlparse(url.strip())
    return (parsed.hostname or '').lower()


def _strip_www(hostname: str) -> str:
    lowered = hostname.strip().lower()
    return lowered[4:] if lowered.startswith('www.') else lowered


def is_same_host(url: str, allowed_host: str, allow_www_alias: bool = True) -> bool:
    """Return True if the URL's hostname matches allowed_host (including optional www/apex equivalence)."""
    host = extract_hostname(url)
    allowed = allowed_host.strip().lower()
    if host == allowed:
        return True
    if allow_www_alias and host and allowed:
        return _strip_www(host) == _strip_www(allowed)
    return False


def normalize_url(url: str, base_url: str | None = None) -> str | None:
    """Resolve and canonicalize an HTTP(S) URL for deduplication.

    Returns None for empty strings, fragment-only links, or non-HTTP(S) schemes.
    """
    if not url:
        return None
    raw = url.strip()
    if not raw or raw.lower().startswith(IGNORED_SCHEMES):
        return None

    resolved = urljoin(base_url, raw) if base_url else raw
    parsed = urlparse(resolved)
    scheme = parsed.scheme.lower()
    if scheme not in ('http', 'https') or not parsed.hostname:
        return None

    hostname = parsed.hostname.lower()
    port = parsed.port
    if port is not None and not ((scheme == 'http' and port == 80) or (scheme == 'https' and port == 443)):
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname

    path = parsed.path or '/'

    # Drop common analytics tracking parameters and sort remaining query parameters deterministically.
    filtered_query = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith('utm_')
    ]
    filtered_query.sort()
    query = urlencode(filtered_query)

    return urlunparse((scheme, netloc, path, '', query, ''))
