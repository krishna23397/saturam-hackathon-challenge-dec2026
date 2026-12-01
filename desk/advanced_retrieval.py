"""CH05: Configurable hybrid retrieval and reranking."""

import re
from functools import lru_cache
from time import perf_counter

import numpy as np
import faiss

from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from desk.embeddings import embed_texts
from desk.knowledge import load_knowledge


RERANKER_MODEL = (
    "cross-encoder/ms-marco-MiniLM-L6-v2"
)


def tokenize(text):

    text = text.lower()

    words = re.findall(
        r"[a-z0-9]+(?:-[a-z0-9]+)*",
        text
    )

    # Preserve exact identifiers and their components.
    tokens = []

    for word in words:

        tokens.append(word)

        if "-" in word:
            tokens.extend(word.split("-"))

    return tokens


@lru_cache(maxsize=1)
def get_reranker():

    return CrossEncoder(
        RERANKER_MODEL,
        device="cpu",
        trust_remote_code=False,
        local_files_only=True
    )


def reciprocal_rank_fusion(rankings, k=60):

    scores = {}

    for ranking in rankings:

        for rank, item in enumerate(ranking, 1):

            scores[item] = (
                scores.get(item, 0.0)
                + 1.0 / (k + rank)
            )

    return sorted(
        scores,
        key=lambda item: (-scores[item], item)
    ), scores


class AdvancedRetriever:

    def __init__(self, include_catalog=True):

        start = perf_counter()

        self.chunks = load_knowledge(
            include_catalog=include_catalog
        )

        texts = [
            c["text"] for c in self.chunks
        ]

        vectors = np.ascontiguousarray(
            embed_texts(texts),
            dtype=np.float32
        )

        self.index = faiss.IndexFlatIP(
            vectors.shape[1]
        )

        self.index.add(vectors)

        self.bm25 = BM25Okapi(
            [tokenize(text) for text in texts]
        )

        self.build_seconds = round(
            perf_counter() - start, 4
        )

    def retrieve(
        self,
        question,
        top_k=5,
        hybrid=False,
        rerank=False
    ):

        if not question.strip():
            raise ValueError("Empty question")

        if top_k <= 0:
            raise ValueError("Invalid top_k")

        start = perf_counter()

        candidate_count = min(
            max(20, top_k),
            len(self.chunks)
        )

        query_vector = np.ascontiguousarray(
            embed_texts([question], is_query=True),
            dtype=np.float32
        )

        dense_scores, dense_ids = self.index.search(
            query_vector,
            candidate_count
        )

        dense_ranking = [
            int(i) for i in dense_ids[0]
            if i >= 0
        ]

        dense_map = {
            int(i): float(s)
            for i, s in zip(
                dense_ids[0],
                dense_scores[0]
            )
            if i >= 0
        }

        keyword_ranking = []
        fusion_scores = {}

        candidates = dense_ranking

        if hybrid:

            keyword_scores = self.bm25.get_scores(
                tokenize(question)
            )

            keyword_ranking = sorted(
                range(len(self.chunks)),
                key=lambda i: (
                    -float(keyword_scores[i]), i
                )
            )

            keyword_ranking = [
                i for i in keyword_ranking
                if keyword_scores[i] > 0
            ][:candidate_count]

            candidates, fusion_scores = (
                reciprocal_rank_fusion(
                    [dense_ranking, keyword_ranking]
                )
            )

            candidates = candidates[:candidate_count]

        rerank_scores = {}
        rerank_seconds = 0.0

        if rerank:

            rerank_start = perf_counter()

            pairs = [
                (question, self.chunks[i]["text"])
                for i in candidates
            ]

            scores = get_reranker().predict(
                pairs,
                show_progress_bar=False
            )

            rerank_scores = {
                i: float(s)
                for i, s in zip(candidates, scores)
            }

            candidates = sorted(
                candidates,
                key=lambda i: -rerank_scores[i]
            )

            rerank_seconds = round(
                perf_counter() - rerank_start, 4
            )

        results = []

        for i in candidates[:top_k]:

            results.append({
                **self.chunks[i],
                "similarity": dense_map.get(i),
                "rrf_score": fusion_scores.get(i),
                "rerank_score": rerank_scores.get(i)
            })

        trace = {
            "question": question,
            "hybrid": hybrid,
            "rerank": rerank,
            "dense_ranking": [
                self.chunks[i]["citation"]
                for i in dense_ranking
            ],
            "keyword_ranking": [
                self.chunks[i]["citation"]
                for i in keyword_ranking
            ],
            "candidate_count": len(candidates),
            "final_ranking": [
                c["citation"] for c in results
            ],
            "rerank_seconds": rerank_seconds,
            "retrieval_seconds": round(
                perf_counter() - start, 4
            )
        }

        return results, trace
