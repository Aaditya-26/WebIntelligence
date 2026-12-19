from dataclasses import dataclass, field

from bs4 import BeautifulSoup

from .url_utils import normalize_url


@dataclass
class ParsedPage:
    title: str
    content: str
    links: list[tuple[str, str]] = field(default_factory=list)


def parse_html(html_text: str, base_url: str) -> ParsedPage:
    """Extract title, cleaned visible text, and normalized hyperlinks from HTML."""
    soup = BeautifulSoup(html_text or '', 'html.parser')

    title_text = ''
    if soup.title and soup.title.string:
        title_text = ' '.join(soup.title.string.split())[:500]

    # Collect normalized links before stripping structural tags.
    links: list[tuple[str, str]] = []
    seen_targets: set[str] = set()
    for anchor in soup.find_all('a', href=True):
        normalized_target = normalize_url(anchor.get('href', ''), base_url=base_url)
        if not normalized_target or normalized_target in seen_targets:
            continue
        seen_targets.add(normalized_target)
        anchor_text = ' '.join(anchor.get_text(' ', strip=True).split())[:500]
        links.append((normalized_target, anchor_text))

    for tag in soup(['script', 'style', 'noscript', 'svg', 'iframe', 'nav', 'footer']):
        tag.decompose()

    for tag in soup(['header', 'aside']):
        if tag.find_parent(['main', 'article']) is None:
            tag.decompose()

    body = soup.body if soup.body else soup
    raw_text = body.get_text(separator=' ', strip=True)
    cleaned_content = ' '.join(raw_text.split())

    return ParsedPage(title=title_text, content=cleaned_content, links=links)
