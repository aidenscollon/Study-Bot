"""Smoke test: the whole harness runs offline and writes its report.

Runs as a separate process because run_eval points the backend at its own database
before importing it, which can't be redone inside the test process."""
import json
import os
import subprocess
import sys
from pathlib import Path

RUN_EVAL = Path(__file__).resolve().parents[1] / "run_eval.py"


def test_offline_run_writes_report(tmp_path):
    # Blank Gemini settings prove --offline makes no API calls even without a key.
    env = {**os.environ, "GEMINI_API_KEY": "", "GEMINI_MODEL": "", "BCRYPT_ROUNDS": "4"}
    proc = subprocess.run(
        [sys.executable, str(RUN_EVAL), "--offline", "--scenario", "aiden_eval", "--out", str(tmp_path)],
        capture_output=True, text=True, env=env, timeout=300,
    )
    assert "Done:" in proc.stdout, proc.stdout + proc.stderr
    (run_dir,) = tmp_path.iterdir()
    assert run_dir.name.endswith("-offline")
    assert {p.name for p in run_dir.iterdir()} == {"summary.md", "aiden_eval.md", "results.json"}

    results = json.loads((run_dir / "results.json").read_text())
    (aiden,) = results
    assert len(aiden["uploads"]) == 2 and all(u["chunks"] > 0 for u in aiden["uploads"])
    assert len(aiden["turns"]) == 4
    assert aiden["turns"][0]["user_message"]["route"] == "course_question"
    assert aiden["turns"][0]["assistant_message"]["sources"]            # RAG retrieved something
    assert set(aiden["system_prompts"]) == {"course_question", "schedule"}

    transcript = (run_dir / "aiden_eval.md").read_text()
    assert "Senior (4th year)" in transcript and "Night (21:00–24:00)" in transcript
    assert "<summary>User prompt sent to the model</summary>" in transcript
    assert "Routing accuracy" in (run_dir / "summary.md").read_text()
