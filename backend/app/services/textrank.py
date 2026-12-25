"""Pure-Python TextRank key-point sentence extractor (Phase 3, Step 9).

Ranks sentences on each PDF page using cosine word-overlap similarity and
PageRank power iteration (d=0.85), then returns all sentences in original
reading order with the top key sentences marked for highlighting.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "her", "his", "if", "in", "into", "is", "it", "its", "may", "might", "no",
    "not", "of", "on", "or", "other", "our", "out", "should", "so", "some",
    "such", "than", "that", "the", "their", "them", "then", "there", "these",
    "they", "this", "those", "to", "too", "under", "up", "very", "was", "we",
    "were", "what", "when", "where", "which", "while", "who", "will", "with",
    "would", "you", "your",
}

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])|\n{2,}")
_WORD_RE = re.compile(r"[a-z0-9]+")


def split_sentences(text: str) -> list[str]:
    """Split page text into clean readable sentences."""
    cleaned = re.sub(r"[ \t]+", " ", (text or "").replace("\r\n", "\n").replace("\r", "\n")).strip()
    if not cleaned:
        return []
    parts = [re.sub(r"\s+", " ", seg).strip() for seg in _SENTENCE_SPLIT_RE.split(cleaned)]
    # Ignore tiny fragments like lone numbers or bullets
    return [part for part in parts if len(part) >= 20]


def _tokenize(sentence: str) -> Counter[str]:
    tokens = [
        tok for tok in _WORD_RE.findall(sentence.lower())
        if len(tok) > 1 and tok not in STOPWORDS
    ]
    return Counter(tokens)


def _sentence_similarity(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[w] * b[w] for w in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def score_sentences_textrank(
    sentences: list[str],
    damping: float = 0.85,
    max_iter: int = 50,
    tol: float = 1e-5,
) -> list[float]:
    """Run iterative PageRank over a sentence similarity graph."""
    n = len(sentences)
    if n == 0:
        return []
    if n == 1:
        return [1.0]

    vectors = [_tokenize(s) for s in sentences]
    weights: list[list[float]] = [[0.0] * n for _ in range(n)]
    row_sums: list[float] = [0.0] * n

    for i in range(n):
        for j in range(i + 1, n):
            sim = _sentence_similarity(vectors[i], vectors[j])
            if sim > 0.0:
                weights[i][j] = sim
                weights[j][i] = sim
                row_sums[i] += sim
                row_sums[j] += sim

    scores = [1.0 / n] * n
    base = (1.0 - damping) / n

    for _ in range(max_iter):
        next_scores = [base] * n
        for i in range(n):
            if row_sums[i] == 0.0:
                # Redistribute dangling node weight evenly
                share = damping * scores[i] / n
                for j in range(n):
                    next_scores[j] += share
            else:
                factor = damping * scores[i] / row_sums[i]
                for j in range(n):
                    if weights[i][j] > 0.0:
                        next_scores[j] += factor * weights[i][j]

        delta = sum(abs(next_scores[k] - scores[k]) for k in range(n))
        scores = next_scores
        if delta < tol:
            break

    max_score = max(scores) or 1.0
    return [round(score / max_score, 4) for score in scores]


def extract_page_highlights(
    page_number: int,
    text: str,
    top_ratio: float = 0.35,
    min_highlights: int = 1,
    max_highlights: int = 4,
) -> dict[str, Any]:
    """Mark the highest-ranked key sentences on a single page using TextRank."""
    sentences = split_sentences(text)
    if not sentences:
        return {
            "page_number": page_number,
            "total_sentences": 0,
            "highlighted_count": 0,
            "sentences": [],
        }

    scores = score_sentences_textrank(sentences)
    target_k = max(min_highlights, min(max_highlights, round(len(sentences) * top_ratio)))
    target_k = min(target_k, len(sentences))

    ranked_indices = sorted(range(len(sentences)), key=lambda i: (-scores[i], i))
    rank_by_idx = {idx: rank for rank, idx in enumerate(ranked_indices, start=1)}
    selected = set(ranked_indices[:target_k])

    annotated = [
        {
            "index": idx,
            "text": sentence,
            "score": scores[idx],
            "rank": rank_by_idx[idx] if idx in selected else None,
            "is_highlighted": idx in selected,
        }
        for idx, sentence in enumerate(sentences)
    ]

    return {
        "page_number": page_number,
        "total_sentences": len(sentences),
        "highlighted_count": len(selected),
        "sentences": annotated,
    }


def extract_document_highlights(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group indexed chunks by page_number and run TextRank per page."""
    by_page: dict[int, list[str]] = {}
    for chunk in sorted(chunks, key=lambda c: (int(c["page_number"]), int(c["chunk_index"]))):
        page_num = int(chunk["page_number"])
        by_page.setdefault(page_num, []).append(chunk["content"].strip())

    pages = []
    for page_num in sorted(by_page.keys()):
        merged_text = "\n\n".join(by_page[page_num])
        pages.append(extract_page_highlights(page_num, merged_text))
    return pages
