"""knowledge_base.py: loading, chunking, per-student retrieval, deletion, formatting.
Uses fake deterministic embeddings and a temp Chroma folder: no API key, no network."""
import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

import knowledge_base as kbm
from conftest import make_pdf
from knowledge_base import (
    KnowledgeBase,
    UnsupportedDocumentError,
    extract_pages,
    format_docs,
    split_pages,
    to_sources,
)


@pytest.fixture()
def kb(tmp_path):
    return KnowledgeBase(DeterministicFakeEmbedding(size=64), tmp_path / "chroma")


def add(kb, profile_id, document_id, text, filename="notes.txt", course="CIS 4626"):
    return kb.add_document(profile_id=profile_id, document_id=document_id,
                           filename=filename, course_code=course, pages=[(1, text)])


# --- loading -------------------------------------------------------------------

def test_pdf_pages_keep_their_numbers_and_blank_pages_are_skipped():
    data = make_pdf(["Backpropagation uses the chain rule.", "", "Gradient descent."])
    assert extract_pages("w3.PDF", data) == [
        (1, "Backpropagation uses the chain rule."), (3, "Gradient descent.")]


@pytest.mark.parametrize("name", ["notes.txt", "notes.md"])
def test_text_files_are_one_page(name):
    assert extract_pages(name, "  # Week 1\nAttention.  ".encode()) == [(1, "# Week 1\nAttention.")]


@pytest.mark.parametrize(
    "data, expected",
    [
        ("café — 2×".encode("utf-8"), "café — 2×"),
        ("\ufeffWeek 1".encode("utf-8"), "Week 1"),                       # UTF-8 with BOM
        ("café — naïve".encode("cp1252"), "café — naïve"),                 # Windows
        ("Line one—a\rLine two ≈ 3".encode("mac_roman"), "Line one—a\nLine two ≈ 3"),  # classic Mac
    ],
)
def test_text_encodings_are_detected(data, expected):
    assert extract_pages("n.txt", data) == [(1, expected)]


def test_line_endings_are_normalized_so_paragraphs_split_cleanly():
    pages = extract_pages("n.txt", b"Para one.\r\rPara two.\r\nLine.")
    assert pages == [(1, "Para one.\n\nPara two.\nLine.")]


@pytest.mark.parametrize(
    "name, data, match",
    [
        ("slides.pptx", b"x", "Unsupported file type"),
        ("noext", b"x", "Unsupported file type"),
        ("big.txt", b"x" * (kbm.MAX_UPLOAD_BYTES + 1), "too large"),
        ("empty.txt", b"   \n ", "No text"),
        ("scanned.pdf", make_pdf(["", ""]), "No text"),
        ("broken.pdf", b"%PDF-1.4 not really a pdf", "PDF|No text"),
    ],
)
def test_bad_uploads_are_rejected(name, data, match):
    with pytest.raises(UnsupportedDocumentError, match=match):
        extract_pages(name, data)


# --- chunking ------------------------------------------------------------------

def test_long_pages_are_split_with_overlap_and_metadata():
    text = " ".join(f"Sentence number {i} about attention." for i in range(200))
    chunks = split_pages([(5, text), (6, "Short page.")], {"profile_id": 1, "document_id": 9})
    assert len(chunks) > 3
    assert all(len(c.page_content) <= kbm.CHUNK_SIZE for c in chunks)
    assert {c.metadata["page"] for c in chunks} == {5, 6}
    assert [c.metadata["chunk"] for c in chunks] == list(range(len(chunks)))
    assert all(c.metadata["profile_id"] == 1 and c.metadata["document_id"] == 9 for c in chunks)
    # neighbouring chunks share text (the overlap)
    a, b = chunks[0].page_content, chunks[1].page_content
    assert any(a[-n:] == b[:n] for n in range(20, kbm.CHUNK_OVERLAP + 1))


# --- storing and retrieving ----------------------------------------------------

def test_retrieval_only_returns_this_students_chunks(kb):
    add(kb, 1, 1, "Self-attention lets each token attend to every other token.")
    add(kb, 2, 2, "Self-attention notes belonging to another student.")
    docs = kb.retrieve(1, "self-attention")
    assert docs and all(d.metadata["profile_id"] == 1 for d in docs)
    assert kb.retrieve(3, "self-attention") == []


def test_retrieval_returns_at_most_top_k(kb):
    for i in range(10):
        add(kb, 1, i, f"Topic {i}: a separate paragraph about transformers number {i}.")
    assert len(kb.retrieve(1, "transformers")) == kbm.TOP_K


def test_retrieval_chain_returns_docs_and_formatted_context(kb):
    add(kb, 1, 4, "BERT uses only the encoder stack.", filename="lec3.pdf")
    out = kb.retrieval_chain(1).invoke("BERT")
    assert out["docs"][0].page_content == "BERT uses only the encoder stack."
    assert out["context"].startswith("[Source 1 - lec3.pdf, p. 1 (CIS 4626)]:\nBERT")


def test_retriever_can_be_limited_to_one_course(kb):
    add(kb, 1, 1, "Attention notes.", course="CIS 4626")
    add(kb, 1, 2, "Probability notes.", course="MATH 3080")
    docs = kb.retriever(1, course_code="MATH 3080").invoke("notes")
    assert {d.metadata["course_code"] for d in docs} == {"MATH 3080"}


def test_delete_document_removes_only_its_chunks(kb):
    add(kb, 1, 1, "Keep me.")
    add(kb, 1, 2, "Delete me.")
    kb.delete_document(2)
    assert {d.metadata["document_id"] for d in kb.retrieve(1, "me")} == {1}
    kb.delete_document(999)  # unknown id: no error


def test_delete_profile_removes_all_their_chunks(kb):
    add(kb, 1, 1, "Mine.")
    add(kb, 2, 2, "Theirs.")
    kb.delete_profile(1)
    assert kb.retrieve(1, "x") == []
    assert kb.retrieve(2, "x") != []


def test_knowledge_base_persists_to_disk(tmp_path):
    emb = DeterministicFakeEmbedding(size=64)
    add(KnowledgeBase(emb, tmp_path / "c"), 1, 1, "Saved between restarts.")
    assert KnowledgeBase(emb, tmp_path / "c").retrieve(1, "saved")


def test_nothing_touches_disk_or_api_until_first_use(tmp_path):
    KnowledgeBase(None, tmp_path / "never")  # no embeddings configured, no error
    assert not (tmp_path / "never").exists()


# --- formatting ----------------------------------------------------------------

def test_format_docs_and_sources():
    docs = [
        Document(page_content="Chunk one.", metadata={
            "document_id": 3, "filename": "a.pdf", "page": 2, "course_code": "CIS 4626"}),
        Document(page_content="word " * 100, metadata={
            "document_id": 4, "filename": "b.txt", "page": 1, "course_code": ""}),
    ]
    assert format_docs(docs) == (
        "[Source 1 - a.pdf, p. 2 (CIS 4626)]:\nChunk one.\n\n"
        f"[Source 2 - b.txt, p. 1]:\n{'word ' * 100}")
    sources = to_sources(docs)
    assert [(s.n, s.document_id, s.page, s.course_code) for s in sources] == [
        (1, 3, 2, "CIS 4626"), (2, 4, 1, None)]
    assert len(sources[1].snippet) == 200 and sources[1].snippet.endswith("…")


# --- relevance scores ------------------------------------------------------------

class CountingEmbedding(DeterministicFakeEmbedding):
    queries: int = 0

    def embed_query(self, text):
        object.__setattr__(self, "queries", self.queries + 1)
        return super().embed_query(text)


def test_retrieve_scores_each_chunk_with_one_query_embedding(tmp_path):
    emb = CountingEmbedding(size=64)
    kb = KnowledgeBase(emb, tmp_path / "c")
    for i, text in enumerate(["BERT uses only the encoder.", "GPT uses only the decoder.", "Pasta recipe."]):
        add(kb, 1, i, text)
    docs = kb.retrieve(1, "BERT uses only the encoder.")
    assert emb.queries == 1
    scores = [d.metadata["relevance"] for d in docs]
    assert docs[0].page_content == "BERT uses only the encoder."
    # relevance, not distance: the exact match is 1.0, the most relevant, and first
    assert scores[0] == pytest.approx(1.0) and all(s < 0.99 for s in scores[1:])


def test_similarity_search_type_is_plain_top_k_by_relevance(kb):
    for i in range(6):
        add(kb, 1, i, f"Paragraph {i} about transformers.")
    scores = [d.metadata["relevance"] for d in kb.retrieve(1, "transformers", search_type="similarity")]
    assert len(scores) == kbm.TOP_K and scores == sorted(scores, reverse=True)
    with pytest.raises(ValueError):
        kb.retrieve(1, "x", search_type="bm25")


def test_sources_carry_relevance(kb):
    add(kb, 1, 1, "Self-attention lets tokens attend.")
    (source,) = to_sources(kb.retrieve(1, "Self-attention lets tokens attend."))
    assert source.relevance == pytest.approx(1.0)
