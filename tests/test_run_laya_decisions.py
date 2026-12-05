"""Tests for run_laya_decisions.py with a fake Laya (no network)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_laya_decisions as rld  # noqa: E402

IDS = ["t1", "t2", "t3"]


def files(tmp, reports=None, tasks=None):
    (tmp / "list.json").write_text(json.dumps({"tasks": [{"instance_id": t} for t in IDS]}))
    tasks = tasks or [{"instance_id": t, "issue_text": f"issue {t}"} for t in IDS]
    reports = reports or [{"instance_id": "t1", "valid": True, "report": "report t1"},
                          {"instance_id": "t2", "valid": False, "report": "bad"},
                          {"instance_id": "t3", "valid": True, "report": "report t3"}]
    (tmp / "tasks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in tasks))
    (tmp / "reports.jsonl").write_text("".join(json.dumps(r) + "\n" for r in reports))
    return ["--task-list", str(tmp / "list.json"), "--tasks", str(tmp / "tasks.jsonl"),
            "--reports", str(tmp / "reports.jsonl"), "--out-report", str(tmp / "lr.jsonl"),
            "--out-issue", str(tmp / "li.jsonl")]


def fake_decide(sent):
    def decide(text, url, key):
        sent.append(text)
        return {"choice": "gemma-4", "fallback": False, "attempts": [{"shortened": False}]}
    return decide


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("LAYA_URL", "u")
    monkeypatch.setenv("LAYA_API_KEY", "k")


def test_valid_reports_and_all_issues(tmp_path):
    sent = []
    rld.main(files(tmp_path), decide=fake_decide(sent))
    lr = [json.loads(l) for l in open(tmp_path / "lr.jsonl")]
    li = [json.loads(l) for l in open(tmp_path / "li.jsonl")]
    assert [r["instance_id"] for r in lr] == ["t1", "t3"]
    assert [r["instance_id"] for r in li] == IDS
    assert "bad" not in sent and "report t1" in sent and "issue t2" in sent


def test_refuses_existing_output_and_mismatched_inputs(tmp_path):
    argv = files(tmp_path)
    (tmp_path / "lr.jsonl").write_text("")
    with pytest.raises(SystemExit):
        rld.main(argv, decide=fake_decide([]))
    d = tmp_path / "x"; d.mkdir()
    argv = files(d, reports=[{"instance_id": "t1", "valid": True, "report": "r"}])
    with pytest.raises(SystemExit):
        rld.main(argv, decide=fake_decide([]))


def test_empty_issue_text_stops(tmp_path):
    argv = files(tmp_path, tasks=[{"instance_id": t, "issue_text": "" if t == "t2" else "x"} for t in IDS])
    with pytest.raises(SystemExit):
        rld.main(argv, decide=fake_decide([]))
