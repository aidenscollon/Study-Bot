"""Retrieval accuracy: does RAG find the passage that actually answers the question?

    python evaluation/retrieval_eval.py             # real Gemini embeddings (uses .env)
    python evaluation/retrieval_eval.py --offline   # fake embeddings: tests the script only

Loads the notes in data/sample_materials into a fresh, temporary vector store using the
app's own pipeline (knowledge_base.py: same chunking, embeddings and Chroma settings),
then asks every labelled question in retrieval_questions.py and checks where the
answering passage lands. Only embedding calls are made, so it is quick and cheap.

Compares the two retrieval strategies from the class notebook:
    similarity   plain top-k by relevance
    mmr          maximal marginal relevance (what the app uses): relevant but diverse

Metrics, per strategy:
    hit@1        the answering passage is the first result
    hit@k        it is anywhere in the k results the model sees (k = knowledge_base.TOP_K)
    MRR          mean reciprocal rank: 1 for rank 1, 1/2 for rank 2, ..., 0 if missing
    right file   the first result comes from the file that answers the question

It also compares the best relevance score for answerable vs unanswerable questions and
suggests a value for RAG_LOW_RELEVANCE (the live "weak retrieval" warning threshold).

Output: evaluation/results/<timestamp>-retrieval/retrieval.md and retrieval.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(EVAL_DIR))

from retrieval_questions import ANSWERABLE, MATERIALS, UNANSWERABLE  # noqa: E402

STRATEGIES = ("similarity", "mmr")


def normalize(text: str) -> str:
    return " ".join(text.split()).lower()


def rank_of(passage: str, docs) -> int | None:
    """1-based position of the first returned chunk containing the passage."""
    target = normalize(passage)
    for i, d in enumerate(docs, 1):
        if target in normalize(d.page_content):
            return i
    return None


def build_kb(store_dir: Path, offline: bool):
    from knowledge_base import KnowledgeBase, extract_pages

    if offline:
        from langchain_core.embeddings import DeterministicFakeEmbedding

        embeddings = DeterministicFakeEmbedding(size=64)
    else:
        from lc_gemini import GeminiEmbeddings

        embeddings = GeminiEmbeddings()
    kb = KnowledgeBase(embeddings, store_dir)
    chunks = {}
    for doc_id, (filename, course) in enumerate(MATERIALS.items(), 1):
        data = (ROOT / "data" / "sample_materials" / filename).read_bytes()
        chunks[filename] = kb.add_document(profile_id=1, document_id=doc_id, filename=filename,
                                           course_code=course, pages=extract_pages(filename, data))
    return kb, chunks


def check_passages_exist(kb) -> list[str]:
    """Every labelled passage must be in some chunk, or the question can never score."""
    stored = [normalize(t) for t in kb.store.get()["documents"]]
    return [q.question for q in ANSWERABLE if not any(normalize(q.passage) in t for t in stored)]


def evaluate(kb, delay: float) -> list[dict]:
    from knowledge_base import TOP_K

    rows = []
    for q in [*ANSWERABLE, *UNANSWERABLE]:
        row = {"question": q.question, "file": q.file, "passage": q.passage, "strategies": {}}
        for strategy in STRATEGIES:
            docs = kb.retrieve(1, q.question, search_type=strategy)
            rank = rank_of(q.passage, docs) if q.passage else None
            row["strategies"][strategy] = {
                "rank": rank,
                "top_file": docs[0].metadata["filename"] if docs else None,
                "top_relevance": max((d.metadata["relevance"] for d in docs), default=None),
                "results": [{"file": d.metadata["filename"], "chunk": d.metadata["chunk"],
                             "relevance": d.metadata["relevance"],
                             "start": " ".join(d.page_content.split())[:90]} for d in docs[:TOP_K]],
            }
            if delay:
                time.sleep(delay)
        rows.append(row)
    return rows


def metrics(rows: list[dict], strategy: str) -> dict:
    answerable = [r for r in rows if r["passage"]]
    ranks = [r["strategies"][strategy]["rank"] for r in answerable]
    n = len(answerable)
    return {
        "questions": n,
        "hit@1": sum(r == 1 for r in ranks) / n,
        "hit@k": sum(r is not None for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
        "right_file@1": sum(r["strategies"][strategy]["top_file"] == r["file"] for r in answerable) / n,
    }


def suggest_threshold(rows: list[dict]) -> dict:
    """Best relevance per question, answerable vs not, and a threshold between them.
    Uses the MMR results (what the app uses); the top score is the same either way."""
    def tops(answerable):
        return sorted(r["strategies"]["mmr"]["top_relevance"] for r in rows
                      if bool(r["passage"]) == answerable and r["strategies"]["mmr"]["top_relevance"] is not None)

    yes, no = tops(True), tops(False)
    if not yes or not no:
        return {"answerable": yes, "unanswerable": no, "suggested": None, "separable": None}
    # pick the cut that classifies the most questions correctly; ties -> midpoint of the gap
    candidates = sorted(set(yes + no))
    best, best_correct = None, -1
    for lo, hi in zip(candidates, candidates[1:] + [candidates[-1] + 0.01]):
        cut = (lo + hi) / 2
        correct = sum(s >= cut for s in yes) + sum(s < cut for s in no)
        if correct > best_correct:
            best, best_correct = cut, correct
    return {"answerable": yes, "unanswerable": no, "suggested": round(best, 3),
            "separable": min(yes) > max(no), "correct": best_correct, "total": len(yes) + len(no)}


def report(rows, chunks, thresholds, started, offline, model) -> str:
    from knowledge_base import FETCH_K, MMR_LAMBDA, TOP_K

    out = [f"# Retrieval accuracy ({started})", "",
           f"Embedding model: {model}" + (" (OFFLINE: fake embeddings, numbers are meaningless)" if offline else ""),
           "", "Materials: " + ", ".join(f"{f} ({n} chunks)" for f, n in chunks.items())
           + f". Retrieval: k = {TOP_K}; MMR fetch_k = {FETCH_K}, lambda = {MMR_LAMBDA}.", "",
           "| Strategy | hit@1 | hit@k | MRR | right file first |", "| --- | --- | --- | --- | --- |"]
    for s in STRATEGIES:
        m = metrics(rows, s)
        out.append(f"| {s} | {m['hit@1']:.0%} | {m['hit@k']:.0%} | {m['mrr']:.2f} | {m['right_file@1']:.0%} |")
    out += ["", f"{metrics(rows, 'mmr')['questions']} answerable questions, {len(UNANSWERABLE)} unanswerable.", "",
            "## Weak-retrieval threshold (RAG_LOW_RELEVANCE)", "",
            f"- Best relevance, answerable questions: {', '.join(f'{s:.3f}' for s in thresholds['answerable'])}",
            f"- Best relevance, unanswerable questions: {', '.join(f'{s:.3f}' for s in thresholds['unanswerable'])}"]
    if thresholds["suggested"] is not None:
        out.append(f"- Suggested threshold: **{thresholds['suggested']}** "
                   f"({thresholds['correct']}/{thresholds['total']} questions on the right side; "
                   + ("the two groups separate cleanly" if thresholds["separable"] else "the groups overlap")
                   + "). Set it with RAG_LOW_RELEVANCE in .env.")
    out += ["", "## Per question", "",
            "| Question | Answer in | similarity rank | MMR rank | best relevance |",
            "| --- | --- | --- | --- | --- |"]
    for r in rows:
        sim, mmr = r["strategies"]["similarity"], r["strategies"]["mmr"]
        fmt = lambda x: "—" if not r["passage"] else (str(x) if x else "miss")  # noqa: E731
        out.append(f"| {r['question']} | {r['file'] or '(not in notes)'} | {fmt(sim['rank'])} | "
                   f"{fmt(mmr['rank'])} | {mmr['top_relevance']:.3f} |")
    out += ["", "## Misses and what came back instead", ""]
    misses = [r for r in rows if r["passage"] and not r["strategies"]["mmr"]["rank"]]
    for r in misses:
        out += [f"**{r['question']}** (answer in {r['file']}: \"{r['passage']}\")", ""]
        out += [f"{i}. {x['file']} chunk {x['chunk']} ({x['relevance']:.3f}): {x['start']}…"
                for i, x in enumerate(r["strategies"]["mmr"]["results"], 1)]
        out.append("")
    if not misses:
        out.append("None: MMR found the answering passage for every question.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="fake embeddings: test the script, no API calls")
    ap.add_argument("--delay", type=float, default=None, help="seconds between queries (default 0.5; 0 offline)")
    ap.add_argument("--out", type=Path, default=EVAL_DIR / "results")
    args = ap.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    if not args.offline and not os.getenv("GEMINI_API_KEY", "").strip():
        sys.exit("Missing GEMINI_API_KEY in .env (or use --offline to test the script).")

    store_dir = Path(tempfile.mkdtemp(prefix="studybot-retrieval-"))
    try:
        kb, chunks = build_kb(store_dir, args.offline)
        missing = check_passages_exist(kb)
        if missing:
            sys.exit("These labelled passages are not in any chunk (fix retrieval_questions.py):\n  "
                     + "\n  ".join(missing))
        rows = evaluate(kb, args.delay if args.delay is not None else (0 if args.offline else 0.5))
    finally:
        shutil.rmtree(store_dir, ignore_errors=True)

    thresholds = suggest_threshold(rows)
    from lc_gemini import DEFAULT_EMBEDDING_MODEL

    model = "fake" if args.offline else (os.getenv("EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL)
    started = datetime.now().strftime("%Y-%m-%d %H:%M")
    out_dir = args.out / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-retrieval" + ("-offline" if args.offline else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "retrieval.md").write_text(report(rows, chunks, thresholds, started, args.offline, model),
                                          encoding="utf-8")
    (out_dir / "retrieval.json").write_text(json.dumps(
        {"metrics": {s: metrics(rows, s) for s in STRATEGIES}, "thresholds": thresholds, "rows": rows},
        indent=2, ensure_ascii=False), encoding="utf-8")
    for s in STRATEGIES:
        m = metrics(rows, s)
        print(f"{s:>10}: hit@1 {m['hit@1']:.0%}  hit@k {m['hit@k']:.0%}  MRR {m['mrr']:.2f}")
    if thresholds["suggested"] is not None:
        print(f"Suggested RAG_LOW_RELEVANCE: {thresholds['suggested']}")
    print(f"Done: {out_dir / 'retrieval.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
