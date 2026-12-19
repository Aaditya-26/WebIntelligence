from collections import Counter
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer

from .tokenizer import tokenize_and_filter


@dataclass
class KeywordScore:
    keyword: str
    term_frequency: float
    tfidf_score: float


def _identity(tokens: list[str]) -> list[str]:
    return tokens


def compute_corpus_tfidf(
    documents: list[tuple[int, str]],
    top_k_per_page: int = 15,
) -> dict[int, list[KeywordScore]]:
    """Compute per-page TF and Scikit-learn L2-normalized TF-IDF scores across a crawl corpus.

    Args:
        documents: List of (page_id, raw_text) tuples.
        top_k_per_page: Maximum keywords to retain per page.

    Returns:
        Mapping of page_id -> sorted list of KeywordScore objects.
    """
    tokenized_docs: list[tuple[int, list[str]]] = []
    for page_id, text in documents:
        tokens = tokenize_and_filter(text)
        if tokens:
            tokenized_docs.append((page_id, tokens))

    if not tokenized_docs:
        return {page_id: [] for page_id, _ in documents}

    corpus_tokens = [tokens for _, tokens in tokenized_docs]
    base_kwargs = {
        'lowercase': False,
        'preprocessor': _identity,
        'tokenizer': _identity,
        'token_pattern': None,
    }
    if len(corpus_tokens) >= 4:
        try:
            vectorizer = TfidfVectorizer(max_df=0.85, **base_kwargs)
            tfidf_matrix = vectorizer.fit_transform(corpus_tokens)
        except ValueError:
            # Fallback when all pages share identical terms (e.g. identical SPA shells).
            vectorizer = TfidfVectorizer(**base_kwargs)
            tfidf_matrix = vectorizer.fit_transform(corpus_tokens)
    else:
        vectorizer = TfidfVectorizer(**base_kwargs)
        tfidf_matrix = vectorizer.fit_transform(corpus_tokens)
    feature_names = vectorizer.get_feature_names_out()

    results: dict[int, list[KeywordScore]] = {page_id: [] for page_id, _ in documents}

    for row_idx, (page_id, tokens) in enumerate(tokenized_docs):
        total_tokens = len(tokens)
        counts = Counter(tokens)
        row_vec = tfidf_matrix.getrow(row_idx)

        page_scores: list[KeywordScore] = []
        for col_idx, score in zip(row_vec.indices, row_vec.data):
            term = str(feature_names[col_idx])
            tf_value = counts[term] / total_tokens if total_tokens else 0.0
            page_scores.append(
                KeywordScore(
                    keyword=term,
                    term_frequency=tf_value,
                    tfidf_score=float(score),
                )
            )

        page_scores.sort(key=lambda item: (-item.tfidf_score, -item.term_frequency, item.keyword))
        results[page_id] = page_scores[:top_k_per_page]

    return results
