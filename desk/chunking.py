"""CH04: Fixed-size token chunking."""

import hashlib
from pathlib import Path

from desk.embeddings import get_model

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50


def chunk_document(
    text,
    filename,
    chunk_size=CHUNK_SIZE,
    overlap=CHUNK_OVERLAP
):
    """Split documents using embedding-model tokens."""

    if not 0 <= overlap < chunk_size <= 500:
        raise ValueError("Invalid chunk configuration")

    if not text.strip():
        return []

    tokenizer = get_model().tokenizer

    encoded = tokenizer(
        text,
        add_special_tokens=False,
        return_offsets_mapping=True,
        truncation=False,
        verbose=False
    )

    token_ids = encoded["input_ids"]
    offsets = encoded["offset_mapping"]

    document_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    chunks = []
    start = 0
    chunk_number = 1

    while start < len(token_ids):

        end = min(
            start + chunk_size,
            len(token_ids)
        )

        char_start = (
            0 if start == 0
            else offsets[start][0]
        )

        char_end = (
            len(text) if end == len(token_ids)
            else offsets[end - 1][1]
        )

        chunk_text = text[char_start:char_end]

        actual_tokens = len(tokenizer.encode(
            chunk_text,
            add_special_tokens=False,
            truncation=False
        ))

        if actual_tokens > chunk_size:
            raise ValueError(
                "Chunk exceeds configured token limit"
            )

        citation = f"{filename}#{chunk_number}"

        chunk_id = hashlib.sha256(
            (
                f"{citation}:{document_hash}:"
                f"{start}:{end}"
            ).encode("utf-8")
        ).hexdigest()

        chunks.append({
            "chunk_id": chunk_id,
            "citation": citation,
            "source": filename,
            "chunk_number": chunk_number,
            "text": chunk_text,
            "token_count": actual_tokens,
            "start_token": start,
            "end_token": end,
            "document_hash": document_hash
        })

        if end == len(token_ids):
            break

        start = end - overlap
        chunk_number += 1

    return chunks


def load_policy_chunks(
    directory="data/policies"
):
    """Read Markdown policy files deterministically."""

    directory = Path(directory)

    if not directory.is_dir():
        raise FileNotFoundError(
            "Policy directory not found"
        )

    files = sorted(directory.glob("*.md"))

    if not files:
        raise ValueError("No policy documents found")

    chunks = []

    for path in files:
        text = path.read_text(encoding="utf-8")

        document_chunks = chunk_document(
            text,
            path.name
        )

        if not document_chunks:
            raise ValueError(
                f"Empty policy document: {path.name}"
            )

        chunks.extend(document_chunks)

    return chunks
