import re
import unicodedata


_URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
_EMAIL_RE = re.compile(r'\b[\w.-]+@[\w.-]+\.\w+\b', re.UNICODE)
_ASCII_NOISE_RE = re.compile(r'[0-9!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~]+')
_WHITESPACE_RE = re.compile(r'\s+')


def _is_word_char(ch: str) -> bool:
    """Keep Unicode alphabetic letters and combining marks (e.g. Devanagari matras, Latin accents)."""
    return ch.isalpha() or unicodedata.category(ch).startswith('M')


def clean_text(raw_text: str) -> str:
    """Normalize Unicode text, lowercase, and strip URLs, emails, digits, and punctuation."""
    if not raw_text:
        return ''

    normalized = unicodedata.normalize('NFKC', raw_text).lower()
    without_urls = _URL_RE.sub(' ', normalized)
    without_emails = _EMAIL_RE.sub(' ', without_urls)
    without_ascii_noise = _ASCII_NOISE_RE.sub(' ', without_emails)
    if without_ascii_noise.isascii():
        return _WHITESPACE_RE.sub(' ', without_ascii_noise).strip()

    alpha_only = ''.join(ch if _is_word_char(ch) else ' ' for ch in without_ascii_noise)
    return _WHITESPACE_RE.sub(' ', alpha_only).strip()
