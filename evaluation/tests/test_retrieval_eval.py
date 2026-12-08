"""retrieval_eval.py: metrics, threshold suggestion, the labelled data, and an offline run."""
import json
import os
import subprocess
import sys
from pathlib import Path

from langchain_core.documents import Document

import retrieval_eval as rev
from knowledge_base import extract_pages, split_pages
from retrieval_questions import ANSWERABLE, MATERIALS, UNANSWERABLE

MATERIALS_DIR = Path(__file__).resolve().parents[2] / "data" / "sample_materials"


def test_every_labelled_passage_exists_in_a_chunk_of_its_file():
    """If chunking or the notes change, a passage could stop matching any chunk and its
    question would always score as a miss; catch that here."""
    for q in ANSWERABLE:
        chunks = split_pages(extract_pages(q.file, (MATERIALS_DIR / q.file).read_bytes()), {})
        assert any(rev.normalize(q.passage) in rev.normalize(c.page_content) for c in chunks), q.question


def test_question_files_are_all_materials():
    assert {q.file for q in ANSWERABLE} <= set(MATERIALS)
    assert all(q.passage is None for q in UNANSWERABLE)


def test_rank_of_matches_across_whitespace_and_case():
    docs = [Document(page_content="Other text."), Document(page_content="Uses ONLY   the\nencoder stack.")]
    assert rev.rank_of("uses only the encoder", docs) == 2
    assert rev.rank_of("decoder", docs) is None


def row(rank, top_file="a", file="a", top=0.8, passage="p"):
    strat = {"rank": rank, "top_file": top_file, "top_relevance": top, "results": []}
    return {"question": "q", "file": file if passage else None, "passage": passage,
            "strategies": {"similarity": strat, "mmr": strat}}


def test_metrics():
    rows = [row(1), row(2, top_file="b"), row(None, top_file="b"), row(None, passage=None, top=0.3)]
    m = rev.metrics(rows, "mmr")
    assert m["questions"] == 3
    assert (round(m["hit@1"], 3), round(m["hit@k"], 3), round(m["mrr"], 3)) == (0.333, 0.667, 0.5)
    assert round(m["right_file@1"], 3) == 0.333


def test_threshold_between_separable_groups():
    rows = [row(1, top=0.82), row(1, top=0.75), row(None, passage=None, top=0.52), row(None, passage=None, top=0.40)]
    t = rev.suggest_threshold(rows)
    assert t["separable"] is True and 0.52 < t["suggested"] < 0.75
    assert t["correct"] == t["total"] == 4


def test_threshold_when_groups_overlap():
    rows = [row(1, top=0.6), row(1, top=0.8), row(None, passage=None, top=0.7)]
    t = rev.suggest_threshold(rows)
    assert t["separable"] is False and t["correct"] == 2


def test_offline_run_writes_report(tmp_path):
    env = {**os.environ, "GEMINI_API_KEY": ""}
    proc = subprocess.run([sys.executable, str(Path(rev.__file__)), "--offline", "--out", str(tmp_path)],
                          capture_output=True, text=True, env=env, timeout=300)
    assert "Done:" in proc.stdout, proc.stdout + proc.stderr
    (out,) = tmp_path.iterdir()
    data = json.loads((out / "retrieval.json").read_text())
    assert set(data["metrics"]) == {"similarity", "mmr"}
    assert len(data["rows"]) == len(ANSWERABLE) + len(UNANSWERABLE)
    assert "| similarity |" in (out / "retrieval.md").read_text()
