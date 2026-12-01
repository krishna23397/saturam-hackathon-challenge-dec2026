"""CH05: Structure-aware enterprise knowledge preparation."""

import csv
import re
import hashlib
from pathlib import Path
from datetime import date

from desk.embeddings import get_model

MAX_TOKENS = 500


def token_count(text):
    return len(
        get_model().tokenizer.encode(
            text,
            add_special_tokens=False
        )
    )


def make_chunk(citation, text, **metadata):

    count = token_count(text)

    if count > MAX_TOKENS:
        raise ValueError(
            f"Chunk exceeds token limit: {citation}"
        )

    return {
        "chunk_id": hashlib.sha256(
            (citation + "\n" + text).encode()
        ).hexdigest(),
        "citation": citation,
        "text": text,
        "token_count": count,
        **metadata
    }


def policy_chunks(path):

    raw = path.read_text()

    title_match = re.search(
        r"^#\s+(.+)$", raw, re.M
    )

    title = (
        title_match.group(1)
        if title_match else path.stem
    )

    date_match = re.search(
        r"Effective date:\s*(\d{4}-\d{2}-\d{2})",
        raw
    )

    effective_date = (
        date_match.group(1)
        if date_match else None
    )

    if effective_date:
        date.fromisoformat(effective_date)

    family = re.sub(
        r"_\d{4}$", "", path.stem
    )

    sections = []
    section = title
    lines = []

    for line in raw.splitlines():

        heading = re.match(
            r"^#{1,6}\s+(.+)$", line
        )

        if heading:

            if any(x.strip() for x in lines):
                sections.append(
                    (section, "\n".join(lines).strip())
                )

            section = heading.group(1)
            lines = []

        elif not line.startswith("Effective date:"):
            lines.append(line)

    if any(x.strip() for x in lines):
        sections.append(
            (section, "\n".join(lines).strip())
        )

    chunks = []

    for section, body in sections:

        prefix = (
            f"Document: {title}\n"
            f"Section: {section}\n"
            f"Effective date: "
            f"{effective_date or 'unknown'}\n\n"
        )

        # Keep contiguous Markdown tables together.
        blocks = []
        buffer = []
        mode = None

        for line in body.splitlines():

            is_table = line.strip().startswith("|")

            if buffer and mode != is_table:
                blocks.append("\n".join(buffer))
                buffer = []

            buffer.append(line)
            mode = is_table

        if buffer:
            blocks.append("\n".join(buffer))

        current = ""

        def emit(content):

            if not content.strip():
                return

            citation = (
                f"{path.name}#{len(chunks)+1}"
            )

            chunks.append(
                make_chunk(
                    citation,
                    prefix + content.strip(),
                    source=path.name,
                    source_type="policy",
                    title=title,
                    section=section,
                    effective_date=effective_date,
                    policy_family=family,
                    sku=None
                )
            )

        for block in blocks:

            candidate = (
                current + "\n\n" + block
            ).strip()

            if token_count(prefix + candidate) <= MAX_TOKENS:
                current = candidate
                continue

            emit(current)
            current = ""

            if token_count(prefix + block) > MAX_TOKENS:
                raise ValueError(
                    f"Oversized logical block in {path.name}; "
                    "manual subdivision required"
                )

            current = block

        emit(current)

    if not chunks:
        raise ValueError(f"No content: {path}")

    return chunks


def catalog_chunks(path="data/catalog.csv"):

    chunks = []

    with Path(path).open() as file:

        for row in csv.DictReader(file):

            sku = row["sku"]

            text = (
                f"Product catalog record\n"
                f"SKU: {sku}\n"
                f"Product name: {row['name']}\n"
                f"Category: {row['category']}\n"
                f"Unit price: INR {row['unit_price']}\n"
                f"Recorded stock: {row['stock']}\n"
                f"Specifications: {row['specs']}\n"
                "Inventory is a catalog snapshot, "
                "not verified live availability."
            )

            chunks.append(
                make_chunk(
                    f"catalog.csv#{sku}",
                    text,
                    source="catalog.csv",
                    source_type="catalog",
                    title=row["name"],
                    section="Product record",
                    effective_date=None,
                    policy_family=None,
                    sku=sku
                )
            )

    return chunks


def load_knowledge(include_catalog=True):

    chunks = []

    for path in sorted(
        Path("data/policies").glob("*.md")
    ):
        chunks.extend(policy_chunks(path))

    if include_catalog:
        chunks.extend(catalog_chunks())

    citations = [c["citation"] for c in chunks]

    if len(citations) != len(set(citations)):
        raise ValueError("Duplicate citations")

    if not chunks:
        raise ValueError("Empty knowledge corpus")

    return chunks
