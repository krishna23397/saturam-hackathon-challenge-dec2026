"""CH04: Local semantic embeddings."""

import numpy as np
from functools import lru_cache
from sentence_transformers import SentenceTransformer

MODEL_NAME = "BAAI/bge-small-en-v1.5"

QUERY_PREFIX = (
    "Represent this sentence for searching "
    "relevant passages: "
)


@lru_cache(maxsize=1)
def get_model():
    """Load one embedding model per process."""

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu",
        trust_remote_code=False,
        local_files_only=True
    )

    usable_tokens = (
        model.max_seq_length
        - model.tokenizer.num_special_tokens_to_add(
            pair=False
        )
    )

    if usable_tokens < 500:
        raise ValueError(
            "Embedding model cannot support "
            "500-token chunks"
        )

    return model


def embed_texts(texts, is_query=False):
    """Generate normalized float32 vectors."""

    if not texts or any(
        not text.strip() for text in texts
    ):
        raise ValueError("Empty embedding input")

    model = get_model()

    inputs = [
        QUERY_PREFIX + text if is_query else text
        for text in texts
    ]

    # Reject oversized inputs instead of silently
    # truncating business information.
    for text in inputs:
        tokens = model.tokenizer.encode(
            text,
            add_special_tokens=True,
            truncation=False
        )

        if len(tokens) > model.max_seq_length:
            raise ValueError(
                "Embedding input exceeds model capacity"
            )

    vectors = model.encode(
        inputs,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )

    vectors = np.ascontiguousarray(
        vectors,
        dtype=np.float32
    )

    if not np.isfinite(vectors).all():
        raise ValueError("Invalid embedding values")

    return vectors
