"""Upload / list / delete course materials, through the API. The knowledge base is the
offline one from conftest (fake embeddings, temp folder)."""
from conftest import make_pdf, make_user
from knowledge_base import get_knowledge_base
from llm import LLMUnavailableError
from main import api


def upload(client, profile_id, name="week3.txt", data=b"Self-attention lets tokens attend to each other.",
           course_code=None, headers=None):
    form = {"course_code": course_code} if course_code is not None else {}
    return client.post(f"/profiles/{profile_id}/documents", files={"file": (name, data)}, data=form,
                       headers=headers)


def test_upload_text_file(client, profile, offline_ai):
    r = upload(client, profile["profile_id"], course_code="  CIS 4626 ")
    assert r.status_code == 201
    doc = r.json()
    assert doc["filename"] == "week3.txt" and doc["course_code"] == "CIS 4626"
    assert (doc["pages"], doc["chunks"]) == (1, 1)
    assert doc["created_at"].endswith("Z")
    assert offline_ai.retrieve(profile["profile_id"], "attention")[0].metadata["document_id"] == doc["document_id"]


def test_upload_pdf_counts_pages_with_text(client, profile):
    r = upload(client, profile["profile_id"], "slides.pdf", make_pdf(["Intro to BERT", "", "GPT is a decoder"]))
    assert r.status_code == 201
    assert r.json()["pages"] == 2 and r.json()["course_code"] is None


def test_bad_upload_is_422_and_nothing_saved(client, profile):
    pid = profile["profile_id"]
    assert upload(client, pid, "slides.pptx").status_code == 422
    assert upload(client, pid, "scan.pdf", make_pdf([""])).status_code == 422
    assert client.get(f"/profiles/{pid}/documents").json() == []


def test_upload_for_another_profile_is_403(client, profile):
    other, _ = make_user(client, "sean")
    for pid in (other["profile_id"], 999):
        assert upload(client, pid).status_code == 403
        assert client.get(f"/profiles/{pid}/documents").status_code == 403


def test_list_is_per_profile(client, profile):
    pid = profile["profile_id"]
    upload(client, pid, "a.txt")
    upload(client, pid, "b.md")
    other, headers = make_user(client, "sean")
    assert upload(client, other["profile_id"], "theirs.txt", headers=headers).status_code == 201
    assert [d["filename"] for d in client.get(f"/profiles/{pid}/documents").json()] == ["a.txt", "b.md"]


def test_delete_document_removes_row_and_chunks(client, profile, offline_ai):
    pid = profile["profile_id"]
    doc = upload(client, pid).json()
    assert client.delete(f"/documents/{doc['document_id']}").status_code == 204
    assert client.get(f"/profiles/{pid}/documents").json() == []
    assert offline_ai.retrieve(pid, "attention") == []
    assert client.delete(f"/documents/{doc['document_id']}").status_code == 404


def test_deleting_profile_removes_their_chunks(client, profile, offline_ai):
    pid = profile["profile_id"]
    upload(client, pid)
    client.delete(f"/profiles/{pid}")
    assert offline_ai.retrieve(pid, "attention") == []


def test_embedding_failure_saves_nothing(client, profile, offline_ai):
    class FailingKB:
        def __init__(self):
            self.deleted = []

        def add_document(self, **kwargs):
            raise LLMUnavailableError("embedding API down")

        def delete_document(self, document_id):
            self.deleted.append(document_id)

    failing = FailingKB()
    api.dependency_overrides[get_knowledge_base] = lambda: failing
    pid = profile["profile_id"]
    r = upload(client, pid)
    assert r.status_code == 503  # via the LLMError handler in main.py
    assert failing.deleted  # partial chunks cleaned up
    assert client.get(f"/profiles/{pid}/documents").json() == []
