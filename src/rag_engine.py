"""Hybrid RAG Engine for Zippto Night Owl documentation (Phase 6).

Combines BM25 lexical ranking and sublinear TF-IDF cosine similarity (unigrams
+ bigrams) using Reciprocal Rank Fusion (RRF). Runs cleanly with zero external
downloads using Python stdlib, and indexes real project documentation files.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DOC_FILES = [
    "METRIC_DEFINITIONS.md",
    "DATA_DICTIONARY.md",
    "DATASET_INSPECTION.md",
    "BUSINESS_QUESTION_MAPPING.md",
    "PROJECT_ARCHITECTURE.md",
    "PHASE2_DATA_QUALITY_STATUS.md",
    "SQL_RESULTS_VALIDATION.md",
    "database/database_documentation.md",
    "reports/phase4/PHASE4_REPORT.md",
    "docs/DASHBOARD_DOCUMENTATION.md",
    "docs/AI_ASSISTANT_DOCUMENTATION.md",
    "docs/FORECASTING_DOCUMENTATION.md",
    "docs/BUSINESS_INSIGHTS.md",
    "docs/REPORT_DOCUMENTATION.md",
]

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "of",
    "to", "in", "for", "on", "with", "at", "by", "from", "as", "into", "about",
    "or", "and", "if", "then", "than", "that", "this", "these", "those", "it",
    "its", "we", "our", "you", "your", "do", "does", "did", "can", "could",
    "what", "which", "who", "whom", "how", "when", "where", "why", "there",
    "here", "all", "any", "each", "more", "most", "some", "no", "not", "only",
    "over", "under", "between", "after", "before", "during", "per",
}

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str, include_bigrams: bool = True) -> list[str]:
    raw = [t for t in _TOKEN_RE.findall(text.lower()) if len(t) > 1 and t not in _STOPWORDS]
    if not include_bigrams or len(raw) < 2:
        return raw
    bigrams = [f"{raw[i]}_{raw[i + 1]}" for i in range(len(raw) - 1)]
    return raw + bigrams


@dataclass
class DocChunk:
    chunk_id: str
    source_file: str
    section: str
    content: str
    tokens_uni: list[str]
    tokens_hybrid: list[str]


class HybridRAGEngine:
    """In-memory Hybrid BM25 + TF-IDF Cosine + RRF retriever over Markdown docs."""

    def __init__(self, root_dir: Path | None = None, doc_files: list[str] | None = None) -> None:
        self.root_dir = root_dir or Path(".")
        self.doc_files = doc_files or list(DEFAULT_DOC_FILES)
        self.chunks: list[DocChunk] = []
        self._bm25_idf: dict[str, float] = {}
        self._bm25_tf: list[Counter[str]] = []
        self._avgdl: float = 1.0
        self._tfidf_vecs: list[dict[str, float]] = []
        self._tfidf_norms: list[float] = []
        self._vec_idf: dict[str, float] = {}
        self._build_index()

    def _split_markdown_sections(self, rel_path: str, text: str) -> list[DocChunk]:
        chunks: list[DocChunk] = []
        heading_stack: list[str] = []
        buffer: list[str] = []

        def _flush() -> None:
            body = "\n".join(buffer).strip()
            if len(body) < 40:
                buffer.clear()
                return
            section = " > ".join(heading_stack) if heading_stack else "Overview"
            # Split overly long sections on paragraph boundaries (~1,400 chars max)
            parts: list[str] = []
            current = ""
            for para in body.split("\n\n"):
                if len(current) + len(para) > 1400 and current:
                    parts.append(current.strip())
                    current = para
                else:
                    current = f"{current}\n\n{para}" if current else para
            if current.strip():
                parts.append(current.strip())
            for idx, part in enumerate(parts):
                sec_label = section if len(parts) == 1 else f"{section} (Part {idx + 1})"
                searchable = f"{rel_path} {sec_label}\n{part}"
                chunks.append(
                    DocChunk(
                        chunk_id=f"{rel_path}::{len(chunks)}",
                        source_file=rel_path,
                        section=sec_label,
                        content=part,
                        tokens_uni=_tokenize(searchable, include_bigrams=False),
                        tokens_hybrid=_tokenize(searchable, include_bigrams=True),
                    )
                )
            buffer.clear()

        for line in text.splitlines():
            m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
            if m:
                _flush()
                level = len(m.group(1))
                title = m.group(2).strip()
                heading_stack = heading_stack[: level - 1]
                heading_stack.append(title)
            else:
                buffer.append(line)
        _flush()
        return chunks

    def _build_index(self) -> None:
        all_chunks: list[DocChunk] = []
        for rel in self.doc_files:
            p = self.root_dir / rel
            if not p.exists():
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            all_chunks.extend(self._split_markdown_sections(rel, text))

        self.chunks = all_chunks
        n = len(all_chunks)
        if n == 0:
            return

        # BM25 statistics (unigrams)
        df_bm25: Counter[str] = Counter()
        lengths: list[int] = []
        self._bm25_tf = []
        for ch in all_chunks:
            tf = Counter(ch.tokens_uni)
            self._bm25_tf.append(tf)
            lengths.append(len(ch.tokens_uni))
            for tok in tf:
                df_bm25[tok] += 1
        self._avgdl = max(1.0, sum(lengths) / n)
        self._bm25_idf = {
            tok: math.log(1.0 + (n - df + 0.5) / (df + 0.5))
            for tok, df in df_bm25.items()
        }

        # Sublinear TF-IDF vectors (unigrams + bigrams)
        df_vec: Counter[str] = Counter()
        tf_vec_list: list[Counter[str]] = []
        for ch in all_chunks:
            tf = Counter(ch.tokens_hybrid)
            tf_vec_list.append(tf)
            for tok in tf:
                df_vec[tok] += 1
        self._vec_idf = {
            tok: math.log((n + 1.0) / (df + 1.0)) + 1.0
            for tok, df in df_vec.items()
        }
        self._tfidf_vecs = []
        self._tfidf_norms = []
        for tf in tf_vec_list:
            vec = {tok: (1.0 + math.log(cnt)) * self._vec_idf[tok] for tok, cnt in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._tfidf_vecs.append(vec)
            self._tfidf_norms.append(norm)

    def retrieve(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        """Retrieve top_k relevant documentation chunks via BM25 + TF-IDF RRF."""
        if not self.chunks or not query.strip():
            return []

        q_uni = _tokenize(query, include_bigrams=False)
        q_hyb = _tokenize(query, include_bigrams=True)
        if not q_uni:
            return []

        # 1. BM25 scores
        k1, b = 1.5, 0.75
        bm25_scores: list[tuple[int, float]] = []
        for idx, ch in enumerate(self.chunks):
            tf = self._bm25_tf[idx]
            dl = len(ch.tokens_uni)
            score = 0.0
            for tok in q_uni:
                freq = tf.get(tok, 0)
                if freq == 0:
                    continue
                idf = self._bm25_idf.get(tok, 0.0)
                denom = freq + k1 * (1.0 - b + b * dl / self._avgdl)
                score += idf * (freq * (k1 + 1.0)) / denom
            if score > 0:
                bm25_scores.append((idx, score))
        bm25_scores.sort(key=lambda x: x[1], reverse=True)
        bm25_ranks = {idx: rank for rank, (idx, _) in enumerate(bm25_scores[:30], start=1)}
        bm25_raw = dict(bm25_scores)

        # 2. Sublinear TF-IDF cosine similarity (unigrams + bigrams)
        q_tf = Counter(q_hyb)
        q_vec = {
            tok: (1.0 + math.log(cnt)) * self._vec_idf[tok]
            for tok, cnt in q_tf.items()
            if tok in self._vec_idf
        }
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        vec_scores: list[tuple[int, float]] = []
        if q_vec:
            for idx, dvec in enumerate(self._tfidf_vecs):
                dot = sum(val * dvec[tok] for tok, val in q_vec.items() if tok in dvec)
                if dot > 0:
                    vec_scores.append((idx, dot / (q_norm * self._tfidf_norms[idx])))
        vec_scores.sort(key=lambda x: x[1], reverse=True)
        vec_ranks = {idx: rank for rank, (idx, _) in enumerate(vec_scores[:30], start=1)}
        vec_raw = dict(vec_scores)

        # 3. Reciprocal Rank Fusion (RRF)
        candidate_ids = set(bm25_ranks) | set(vec_ranks)
        fused: list[tuple[int, float]] = []
        rrf_k = 60.0
        for idx in candidate_ids:
            rrf = 0.0
            if idx in bm25_ranks:
                rrf += 1.0 / (rrf_k + bm25_ranks[idx])
            if idx in vec_ranks:
                rrf += 1.0 / (rrf_k + vec_ranks[idx])
            fused.append((idx, rrf))
        fused.sort(key=lambda x: x[1], reverse=True)

        results: list[dict[str, Any]] = []
        for idx, rrf_score in fused[:top_k]:
            ch = self.chunks[idx]
            results.append({
                "source_file": ch.source_file,
                "section": ch.section,
                "content": ch.content,
                "rrf_score": round(rrf_score, 5),
                "bm25_score": round(bm25_raw.get(idx, 0.0), 3),
                "cosine_score": round(vec_raw.get(idx, 0.0), 3),
            })
        return results

    def stats(self) -> dict[str, Any]:
        return {
            "documents_indexed": len({c.source_file for c in self.chunks}),
            "chunks_indexed": len(self.chunks),
            "files": sorted({c.source_file for c in self.chunks}),
        }
