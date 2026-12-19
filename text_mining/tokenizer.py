from functools import lru_cache
import unicodedata

from nltk import FreqDist
from nltk.corpus import stopwords as nltk_stopwords
from nltk.tokenize import WhitespaceTokenizer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from .cleaner import clean_text


_TOKENIZER = WhitespaceTokenizer()

WEB_BOILERPLATE_STOPWORDS = frozenset({
    'http', 'https', 'www', 'com', 'org', 'edu', 'gov', 'html', 'php',
    'menu', 'home', 'skip', 'main', 'footer', 'header', 'copyright',
    'privacy', 'policy', 'terms', 'cookie', 'cookies', 'login', 'logout',
    'signup', 'faq', 'faqs', 'help', 'click', 'site', 'sites', 'contact',
    'navigation', 'breadcrumb', 'says',
})


@lru_cache(maxsize=1)
def get_stop_words() -> frozenset[str]:
    """Load English stopwords from NLTK, falling back to Scikit-learn's built-in list."""
    base_words = set(ENGLISH_STOP_WORDS) | WEB_BOILERPLATE_STOPWORDS
    try:
        base_words.update(nltk_stopwords.words('english'))
    except LookupError:
        pass
    return frozenset(base_words)


def _letter_count(token: str) -> int:
    """Count non-combining alphabetic characters so standalone marks are ignored."""
    if token.isascii():
        return len(token) if token.isalpha() else 0
    return sum(1 for ch in token if ch.isalpha() and not unicodedata.category(ch).startswith('M'))


def tokenize_and_filter(raw_text: str, min_length: int = 2, max_tokens: int = 3000) -> list[str]:
    """Clean Unicode text, tokenize with NLTK, and remove English and boilerplate stopwords."""
    cleaned = clean_text(raw_text)
    if not cleaned:
        return []

    stop_words = get_stop_words()
    tokens = _TOKENIZER.tokenize(cleaned)
    filtered: list[str] = []
    for tok in tokens:
        if tok not in stop_words and _letter_count(tok) >= min_length:
            filtered.append(tok)
            if len(filtered) >= max_tokens:
                break
    return filtered


def compute_word_frequencies(tokens: list[str]) -> dict[str, int]:
    """Return word frequency counts using NLTK FreqDist."""
    return dict(FreqDist(tokens))
