"""Course-material knowledge base: the RAG half of the `course_question` route.

Same pipeline as the class VectorDB/RAG notebook, applied to files students upload:

    upload (PDF / .txt / .md)
      -> extract text per page                       (pypdf)
      -> split into overlapping chunks               (RecursiveCharacterTextSplitter)
      -> embed + store with metadata                 (GeminiEmbeddings -> Chroma)

    question
      -> MMR retriever, filtered to THIS student     (Chroma, search_type="mmr")
      -> format_docs: "[Source N - file, p. X]"      (LCEL: retriever | format_docs)
      -> injected into the user prompt for the LLM   (chat.py / user_prompt_builder.py)

Design choices (documented for the report):
  - One persistent Chroma collection for everyone; every chunk carries `profile_id`, and
    every search filters on it, so a student only ever retrieves their own materials.
  - chunk_size 1000 / overlap 150 characters: lecture notes and slides make most points
    in a paragraph or two, so ~1000 characters keeps an idea whole, and the overlap keeps
    sentences that straddle a boundary retrievable. (The notebook used 300/50 on toy text.)
  - MMR with k=4, fetch_k=16, lambda_mult=0.5: fetch the 16 closest chunks, then pick 4
    that are relevant but not near-duplicates (slides repeat themselves a lot).
  - Cosine distance, the usual choice for text embeddings.

Configuration (.env): CHROMA_DIR (optional; default <folder of APP_DB_PATH>/chroma, i.e.
backend/data/chroma, which .gitignore already excludes), EMBEDDING_MODEL (lc_gemini.py).
"""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_text_splitters import RecursiveCharacterTextSplitter

COLLECTION_NAME = "course_materials"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
TOP_K = 4
FETCH_K = 16
MMR_LAMBDA = 0.5

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


class UnsupportedDocumentError(ValueError):
    """Bad upload: wrong type, too big, unreadable, or no extractable text. -> 422"""


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def decode_text(data: bytes) -> str:
    """Decode an uploaded text file. UTF-8 first (with or without a BOM). Otherwise
    guess the legacy encoding: a file whose lines end in a bare carriage return was
    saved the classic-Mac way, almost always in Mac OS Roman; anything else is most
    likely Windows-1252."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    if b"\r" in data and b"\n" not in data:
        return data.decode("mac_roman")
    return data.decode("cp1252", errors="replace")

def extract_pages(filename: str, data: bytes) -> list[tuple[int, str]]:
    """[(page_number, text), ...] for a PDF; a text file is a single page 1."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedDocumentError(
            f"Unsupported file type '{ext or filename}'. Upload a PDF, .txt or .md file.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UnsupportedDocumentError(
            f"File is too large (max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")

    if ext == ".pdf":
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            reader = PdfReader(io.BytesIO(data))
            pages = [(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
        except (PdfReadError, ValueError, KeyError) as exc:
            raise UnsupportedDocumentError(f"Could not read the PDF: {exc}") from exc
    else:
        pages = [(1, decode_text(data))]
    # Old Mac (\r) and Windows (\r\n) line endings -> \n, so the splitter can find
    # line and paragraph breaks instead of cutting mid-sentence.
    pages = [(n, t.replace("\r\n", "\n").replace("\r", "\n")) for n, t in pages]
    pages = [(n, t.strip()) for n, t in pages if t and t.strip()]
    if not pages:
        raise UnsupportedDocumentError(
            "No text could be extracted. If this is a scanned PDF, it needs OCR first.")
    return pages


def split_pages(pages: Iterable[tuple[int, str]], metadata: dict[str, Any]) -> list[Document]:
    """Chunk each page separately, so every chunk keeps an exact page number."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks: list[Document] = []
    for page, text in pages:
        for piece in splitter.split_text(text):
            chunks.append(Document(page_content=piece,
                                   metadata={**metadata, "page": page, "chunk": len(chunks)}))
    return chunks


# ---------------------------------------------------------------------------
# Formatting retrieved chunks for the prompt (the notebook's format_docs)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Source:
    n: int
    document_id: int
    filename: str
    page: int | None
    course_code: str | None
    snippet: str
    relevance: float | None = None  # cosine similarity to the query, 1.0 = identical (see retrieve)


def to_sources(docs: list[Document], snippet_chars: int = 200) -> list[Source]:
    out = []
    for i, d in enumerate(docs, 1):
        m = d.metadata
        text = " ".join(d.page_content.split())
        out.append(Source(
            n=i,
            document_id=int(m.get("document_id", 0)),
            filename=str(m.get("filename", "unknown")),
            page=m.get("page"),
            course_code=m.get("course_code") or None,
            snippet=text if len(text) <= snippet_chars else text[:snippet_chars - 1] + "…",
            relevance=m.get("relevance"),
        ))
    return out


def source_label(doc: Document, n: int) -> str:
    m = doc.metadata
    label = f"Source {n} - {m.get('filename', 'unknown')}"
    if m.get("page"):
        label += f", p. {m['page']}"
    if m.get("course_code"):
        label += f" ({m['course_code']})"
    return label


def format_docs(docs: list[Document]) -> str:
    """'[Source 1 - notes.pdf, p. 3 (CIS 4626)]:\\n<chunk text>' blocks, as in the notebook."""
    return "\n\n".join(f"[{source_label(d, i)}]:\n{d.page_content}" for i, d in enumerate(docs, 1))


# ---------------------------------------------------------------------------
# The knowledge base
# ---------------------------------------------------------------------------

def default_chroma_dir() -> Path:
    configured = os.getenv("CHROMA_DIR", "").strip()
    if configured:
        return Path(configured)
    from database import db  # the same folder as the SQLite file

    return db.db_path.parent / "chroma"


class KnowledgeBase:
    def __init__(self, embeddings: Embeddings | None = None,
                 persist_directory: str | Path | None = None,
                 collection_name: str = COLLECTION_NAME) -> None:
        self._embeddings = embeddings
        self._persist_directory = persist_directory
        self._collection_name = collection_name
        self._store = None  # created on first use: no API key or disk access at import

    @property
    def store(self):
        if self._store is None:
            from langchain_chroma import Chroma

            if self._embeddings is None:
                from lc_gemini import GeminiEmbeddings

                self._embeddings = GeminiEmbeddings()
            directory = Path(self._persist_directory or default_chroma_dir())
            directory.mkdir(parents=True, exist_ok=True)
            self._store = Chroma(
                collection_name=self._collection_name,
                embedding_function=self._embeddings,
                persist_directory=str(directory),
                collection_metadata={"hnsw:space": "cosine"},
            )
        return self._store

    # -- writing ---------------------------------------------------------------

    def add_document(self, *, profile_id: int, document_id: int, filename: str,
                     course_code: str | None, pages: list[tuple[int, str]]) -> int:
        """Chunk, embed and store one document. Returns the number of chunks."""
        metadata = {"profile_id": profile_id, "document_id": document_id,
                    "filename": filename, "course_code": course_code or ""}
        chunks = split_pages(pages, metadata)
        if chunks:
            ids = [f"doc{document_id}-chunk{c.metadata['chunk']}" for c in chunks]
            self.store.add_documents(chunks, ids=ids)
        return len(chunks)

    def _delete_where(self, where: dict) -> None:
        ids = self.store.get(where=where)["ids"]
        if ids:
            self.store.delete(ids=ids)

    def delete_document(self, document_id: int) -> None:
        self._delete_where({"document_id": document_id})

    def delete_profile(self, profile_id: int) -> None:
        self._delete_where({"profile_id": profile_id})

    # -- reading ---------------------------------------------------------------

    def retriever(self, profile_id: int, course_code: str | None = None):
        """MMR retriever limited to one student's (optionally one course's) chunks."""
        where: dict = {"profile_id": profile_id}
        if course_code:
            where = {"$and": [where, {"course_code": course_code}]}
        return self.store.as_retriever(
            search_type="mmr",
            search_kwargs={"k": TOP_K, "fetch_k": FETCH_K, "lambda_mult": MMR_LAMBDA,
                           "filter": where},
        )

    def retrieval_chain(self, profile_id: int, course_code: str | None = None) -> Runnable:
        """LCEL: question -> {"docs": [...], "context": "[Source 1 ...]..."}.

        The notebook's `retriever | format_docs`, but keeping the documents too, so the
        app can store and show which sources an answer used."""
        return self.retriever(profile_id, course_code) | RunnableLambda(
            lambda docs: {"docs": docs, "context": format_docs(docs)})

    def retrieve(self, profile_id: int, query: str, search_type: str = "mmr") -> list[Document]:
        """The chunks for one question, each with metadata["relevance"] added.

        Same result as `retriever(...).invoke(query)` (MMR, this student only), but the
        query is embedded once and reused for scoring, so it costs one embedding call.
        search_type="similarity" skips MMR (plain top-k), for comparing the two.

        Relevance = 1 - cosine distance (1.0 = identical meaning). Careful: despite its
        name, Chroma's similarity_search_by_vector_with_relevance_scores returns the raw
        *distance* (lower = closer), so it is converted here.
        """
        where = {"profile_id": profile_id}
        vector = self.store.embeddings.embed_query(query)
        scored = self.store.similarity_search_by_vector_with_relevance_scores(
            vector, k=FETCH_K, filter=where)
        relevance = {_chunk_key(doc): round(1.0 - distance, 4) for doc, distance in scored}
        if search_type == "similarity":
            docs = [doc for doc, _ in scored[:TOP_K]]
        elif search_type == "mmr":
            docs = self.store.max_marginal_relevance_search_by_vector(
                vector, k=TOP_K, fetch_k=FETCH_K, lambda_mult=MMR_LAMBDA, filter=where)
        else:
            raise ValueError(f"unknown search_type {search_type!r}")
        return [Document(page_content=d.page_content,
                         metadata={**d.metadata, "relevance": relevance.get(_chunk_key(d))})
                for d in docs]


def _chunk_key(doc: Document) -> tuple:
    m = doc.metadata
    return (m.get("document_id"), m.get("chunk"), doc.page_content[:50])


@lru_cache(maxsize=1)
def get_knowledge_base() -> KnowledgeBase:
    """FastAPI dependency. Cheap: nothing connects until the first add or search."""
    return KnowledgeBase()
