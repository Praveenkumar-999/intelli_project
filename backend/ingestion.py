import hashlib
import math
import re
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
import fitz  # PyMuPDF

from backend.config import settings


class LocalDeterministicEmbeddingFunction(EmbeddingFunction[Documents]):
    """Zero-network 384-dim n-gram hash embedding function for offline/sandbox reliability."""

    def __init__(self, dim: int = 384):
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "local_deterministic_hash"

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for text in input:
            vec = [0.0] * self.dim
            tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
            # Word unigrams + bigrams
            features = tokens + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
            if not features:
                features = [text.lower() or "empty"]
            for feat in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


# Persistent ChromaDB client
chroma_client = chromadb.PersistentClient(path=settings.CHROMA_PATH)
_local_ef = LocalDeterministicEmbeddingFunction()


def get_user_collection(user_id: int):
    """Return a user-specific ChromaDB collection."""
    return chroma_client.get_or_create_collection(
        name=f"student_materials_u{user_id}_v1",
        embedding_function=_local_ef,
        metadata={"hnsw:space": "cosine"},
    )


def _detect_section_heading(text: str, current_heading: str) -> str:
    """Heuristically extract the most recent section heading from a page's text."""
    for line in text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        # Match numbered headings, ALL CAPS headings, or Markdown headings
        if re.match(r"^(#+\s+.+|(\d+\.)+\s+[A-Z].+|Unit\s+\d+[:.\s-].+|Chapter\s+\d+[:.\s-].+|Topic\s+\d+[:.\s-].+)$", clean, re.IGNORECASE):
            return clean[:120]
        if len(clean) < 70 and clean.isupper() and len(clean.split()) >= 2:
            return clean[:120]
    return current_heading


def extract_chunks_with_metadata(
    file_path: str,
    filename: str,
    doc_type: str,
    user_id: int,
) -> tuple[list[dict[str, Any]], int]:
    """
    Extract text page-by-page from PDF or TXT files, split into overlapping
    500-800 character chunks, and attach citation metadata.
    """
    ext = Path(file_path).suffix.lower()
    pages: list[tuple[int, str]] = []

    if ext == ".pdf":
        doc = fitz.open(file_path)
        for page_num in range(len(doc)):
            text = doc[page_num].get_text("text").strip()
            if text:
                pages.append((page_num + 1, text))
        total_pages = len(doc)
        doc.close()
    else:
        raw_text = Path(file_path).read_text(encoding="utf-8", errors="ignore")
        # Split long text files into virtual pages (~2000 chars per page) or explicit page breaks
        if "\f" in raw_text:
            raw_pages = raw_text.split("\f")
        else:
            raw_pages = [raw_text[i : i + 2000] for i in range(0, max(len(raw_text), 1), 2000)]
        for idx, page_text in enumerate(raw_pages, start=1):
            clean = page_text.strip()
            if clean:
                pages.append((idx, clean))
        total_pages = max(len(pages), 1)

    chunks: list[dict[str, Any]] = []
    current_heading = "General"

    chunk_size = 650
    step = 500  # 150-char overlap

    for page_num, text in pages:
        current_heading = _detect_section_heading(text, current_heading)
        if len(text) <= chunk_size:
            chunks.append(
                {
                    "text": text,
                    "metadata": {
                        "user_id": user_id,
                        "filename": filename,
                        "doc_type": doc_type,  # "syllabus", "notes", "past_paper"
                        "page": page_num,
                        "section_heading": current_heading,
                    },
                }
            )
            continue

        for i in range(0, len(text), step):
            chunk_text = text[i : i + chunk_size].strip()
            if len(chunk_text) < 40 and i > 0:
                continue
            chunks.append(
                {
                    "text": chunk_text,
                    "metadata": {
                        "user_id": user_id,
                        "filename": filename,
                        "doc_type": doc_type,
                        "page": page_num,
                        "section_heading": current_heading,
                    },
                }
            )
            if i + chunk_size >= len(text):
                break

    return chunks, total_pages


def index_document_chunks(
    user_id: int,
    doc_id: int,
    chunks: list[dict[str, Any]],
) -> int:
    """Persist extracted chunks into the user's ChromaDB collection."""
    if not chunks:
        return 0

    collection = get_user_collection(user_id)
    ids = [f"doc_{doc_id}_chunk_{idx}" for idx in range(len(chunks))]
    documents = [c["text"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return len(chunks)


def delete_document_chunks(user_id: int, filename: str) -> None:
    """Remove all chunks belonging to a specific filename for a user."""
    collection = get_user_collection(user_id)
    try:
        collection.delete(where={"filename": filename})
    except Exception:
        pass
