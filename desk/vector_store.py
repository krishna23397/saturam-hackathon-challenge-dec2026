"""CH04: FAISS storage and incremental ingestion."""

import hashlib
import json
import time
import os
from pathlib import Path

import faiss
import numpy as np

from desk.chunking import (
    load_policy_chunks,
    CHUNK_SIZE,
    CHUNK_OVERLAP
)

from desk.embeddings import (
    embed_texts,
    MODEL_NAME
)

INDEX_DIR = Path(".desk_index")
INDEX_FILE = INDEX_DIR / "policies.faiss"
METADATA_FILE = INDEX_DIR / "metadata.json"

DIMENSIONS = 384

CONFIG = {
    "model": MODEL_NAME,
    "dimensions": DIMENSIONS,
    "chunk_size": CHUNK_SIZE,
    "chunk_overlap": CHUNK_OVERLAP,
    "similarity": "cosine",
    "schema_version": 1
}


def file_hash(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def load_store():
    """Load and validate the local vector store."""

    if not INDEX_FILE.exists():
        raise FileNotFoundError(
            "Index missing. Run desk ingest first."
        )

    if not METADATA_FILE.exists():
        raise FileNotFoundError(
            "Index metadata missing."
        )

    metadata = json.loads(
        METADATA_FILE.read_text(
            encoding="utf-8"
        )
    )

    if metadata["config"] != CONFIG:
        raise ValueError(
            "Index configuration mismatch. "
            "Run desk ingest."
        )

    if metadata["index_hash"] != file_hash(
        INDEX_FILE
    ):
        raise ValueError(
            "Index integrity check failed."
        )

    index = faiss.read_index(
        str(INDEX_FILE)
    )

    chunks = metadata["chunks"]

    if index.d != DIMENSIONS:
        raise ValueError(
            "Vector dimension mismatch"
        )

    if index.ntotal != len(chunks):
        raise ValueError(
            "Index and metadata count mismatch"
        )

    if len({
        c["chunk_id"] for c in chunks
    }) != len(chunks):
        raise ValueError(
            "Duplicate chunk identifiers"
        )

    return index, chunks


def ingest(directory="data/policies"):
    """Build or update the policy vector index."""

    start = time.perf_counter()

    chunks = load_policy_chunks(directory)

    old_vectors = {}
    previous_ids = set()

    if INDEX_FILE.exists() and METADATA_FILE.exists():

        try:
            old_index, old_chunks = load_store()

            for i, chunk in enumerate(old_chunks):
                chunk_id = chunk["chunk_id"]

                old_vectors[chunk_id] = (
                    old_index.reconstruct(i)
                )

            previous_ids = set(old_vectors)

        except (
            ValueError,
            KeyError,
            OSError,
            RuntimeError
        ):
            print(
                "Existing index cannot be reused. "
                "Rebuilding from source."
            )

    missing = [
        chunk for chunk in chunks
        if chunk["chunk_id"] not in old_vectors
    ]

    embedding_start = time.perf_counter()

    new_vectors = {}

    if missing:
        vectors = embed_texts([
            chunk["text"] for chunk in missing
        ])

        new_vectors = {
            chunk["chunk_id"]: vector
            for chunk, vector in zip(
                missing, vectors
            )
        }

    embedding_seconds = round(
        time.perf_counter() - embedding_start,
        4
    )

    ordered_vectors = []

    for chunk in chunks:
        chunk_id = chunk["chunk_id"]

        if chunk_id in old_vectors:
            vector = old_vectors[chunk_id]
        else:
            vector = new_vectors[chunk_id]

        ordered_vectors.append(vector)

    matrix = np.ascontiguousarray(
        ordered_vectors,
        dtype=np.float32
    )

    index = faiss.IndexFlatIP(DIMENSIONS)
    index.add(matrix)

    INDEX_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_index = INDEX_DIR / "policies.tmp"
    temp_metadata = INDEX_DIR / "metadata.tmp"

    faiss.write_index(
        index,
        str(temp_index)
    )

    metadata = {
        "config": CONFIG,
        "index_hash": file_hash(temp_index),
        "chunks": chunks
    }

    temp_metadata.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8"
    )

    os.replace(temp_index, INDEX_FILE)
    os.replace(temp_metadata, METADATA_FILE)

    current_ids = {
        chunk["chunk_id"] for chunk in chunks
    }

    reused = len(chunks) - len(missing)

    summary = {
        "documents": len({
            c["source"] for c in chunks
        }),
        "chunks": len(chunks),
        "vector_records": index.ntotal,
        "embedding_dimensions": index.d,
        "new_embeddings": len(missing),
        "reused_embeddings": reused,
        "removed_chunks": len(
            previous_ids - current_ids
        ),
        "embedding_reuse_pct": round(
            100 * reused / len(chunks), 2
        ),
        "duplicate_ids": (
            len(chunks) - len(current_ids)
        ),
        "embedding_seconds": embedding_seconds,
        "ingestion_seconds": round(
            time.perf_counter() - start, 4
        ),
        "external_embedding_api_calls": 0,
        "external_llm_api_calls": 0
    }

    return summary


def retrieve(question, top_k=4):
    """Return the highest-scoring policy chunks."""

    if not question.strip():
        raise ValueError("Empty search question")

    if top_k <= 0:
        raise ValueError("Invalid top_k")

    start = time.perf_counter()

    index, chunks = load_store()

    query_vector = embed_texts(
        [question],
        is_query=True
    )

    scores, ids = index.search(
        query_vector,
        min(top_k, index.ntotal)
    )

    results = []

    for score, position in zip(
        scores[0], ids[0]
    ):
        if position < 0:
            continue

        chunk = dict(chunks[int(position)])

        chunk["similarity"] = round(
            max(-1.0, min(1.0, float(score))),
            6
        )

        results.append(chunk)

    return results, round(
        time.perf_counter() - start, 4
    )
