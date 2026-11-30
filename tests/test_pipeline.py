"""Tests for the pipeline with fake commands, a fake gate probe and a fake Laya (no network, no Docker)."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stage_routing import pipeline as pl  # noqa: E402

REPORT = "Bug: b\nRelevant files: a.py\nPossible cause: c\nEstimated difficulty: easy\nUncertainties: u"


def fake_run(calls, report_valid=True, explore_exit=0, extract_exit=0, report_id="t1", repair_exit=0):
    """Pretend to run the scripts: write the files they would write."""
    def run(cmd, env):
        calls.append((cmd, env))
        joined = " ".join(cmd)
        if "make_explore_tasks.py" in joined:
            src, dst = cmd[cmd.index("--tasks-in") + 1], cmd[cmd.index("--tasks-out") + 1]
            r = json.loads(open(src).readline()); r.update(fail_to_pass=[], pass_to_pass=[], hints_text="")
            open(dst, "w").write(json.dumps(r) + "\n")
            return 0
        if "supervise_run.py" in joined:
            run_dir = cmd[cmd.index("--runs-dir") + 1]
            os.makedirs(run_dir, exist_ok=True)
            row = {"instance_id": "t1", "status": "ok", "elapsed_sec": 30, "changed_files": [],
                   "repair_usage": {"agent_steps": 5, "input_tokens": 1000, "output_tokens": 50}}
            open(os.path.join(run_dir, "baseline.jsonl"), "w").write(json.dumps(row) + "\n")
            return explore_exit if run_dir.endswith("explore") else repair_exit
        if "extract_reports.py" in joined:
            if extract_exit:
                return extract_exit
            out = cmd[cmd.index("--out") + 1]
            open(out, "w").write(json.dumps({"instance_id": report_id, "valid": report_valid, "report": REPORT}) + "\n")
            return 0
        raise AssertionError(f"unexpected command {cmd}")
    return run


def good_probe(model, base_url, key, prompt):
    return 0.2, prompt.split()[1].rstrip(".") + " 7"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    for k in ("REPAIR_BASE_URL", "REPAIR_API_KEY", "LAYA_URL", "LAYA_API_KEY"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("github_token", "secret")
    for k, v in pl.SANDBOX.items():
        monkeypatch.setenv(k, v)
    tf = tmp_path / "tasks.jsonl"
    tf.write_text(json.dumps({"instance_id": "t1", "hints_text": "h"}) + "\n" + json.dumps({"instance_id": "t2"}) + "\n")
    return tmp_path, tf


def args(tmp, tf, out="out"):
    return ["--task-file", str(tf), "--instance-id", "t1", "--dataset-root", str(tmp), "--out-dir", str(tmp / out)]


def test_full_run_with_laya_choice(setup):
    tmp, tf = setup
    calls = []
    decide = lambda text, url, key: {"choice": "gemma-4", "fallback": False}
    assert pl.main(args(tmp, tf), run=fake_run(calls), decide=decide, probe=good_probe) == 0
    s = json.load(open(tmp / "out" / "summary.json"))
    assert s["repair_model"] == "gemma-4-26B-A4B-it" and s["repair"]["status"] == "ok"
    assert s["explore_gate"]["passed"] and s["repair_gate"]["passed"]
    sup = [c for c in calls if "supervise_run.py" in " ".join(c[0])]
    explore_cmd, repair_cmd = sup[0][0], sup[1][0]
    assert "--repair-cmd-template" in explore_cmd and explore_cmd[explore_cmd.index("--timeout") + 1] == "600"
    assert "--repair-cmd-template" not in repair_cmd and repair_cmd[repair_cmd.index("--timeout") + 1] == "1800"
    assert repair_cmd[repair_cmd.index("--task-file") + 1].endswith("task_full.jsonl")
    assert explore_cmd[explore_cmd.index("--task-file") + 1].endswith("task.jsonl")
    for cmd, env in sup:
        assert "github_token" not in env and "LAYA_API_KEY" not in env
    assert sup[0][1]["REPAIR_MODEL"] == "gemma-4-26B-A4B-it" and sup[1][1]["REPAIR_MODEL"] == "gemma-4-26B-A4B-it"


def test_invalid_report_falls_back_to_qwen(setup):
    tmp, tf = setup
    calls = []
    def decide(*a):
        raise AssertionError("Laya must not be called without a valid report")
    assert pl.main(args(tmp, tf), run=fake_run(calls, report_valid=False), decide=decide, probe=good_probe) == 0
    s = json.load(open(tmp / "out" / "summary.json"))
    assert s["repair_model"] == "qwen3.8" and s["fallback_reason"] == "no valid exploration report"


def test_watchdog_stop_in_exploration_stops_pipeline(setup):
    tmp, tf = setup
    calls = []
    assert pl.main(args(tmp, tf), run=fake_run(calls, explore_exit=2), decide=lambda *a: {"choice": "gemma-4"},
                   probe=good_probe) == 2
    s = json.load(open(tmp / "out" / "summary.json"))
    assert "watchdog" in s["stopped"] and "repair" not in s


def test_failed_gate_stops_before_any_run(setup):
    tmp, tf = setup
    calls = []
    slow = lambda m, b, k, p: (12.0, p.split()[1].rstrip(".") + " 7")
    assert pl.main(args(tmp, tf), run=fake_run(calls), decide=lambda *a: {"choice": "gemma-4"}, probe=slow) == 2
    assert not any("supervise_run.py" in " ".join(c[0]) for c in calls)


def test_existing_folder_and_unknown_task_refused(setup):
    tmp, tf = setup
    (tmp / "taken").mkdir()
    with pytest.raises(SystemExit):
        pl.main(args(tmp, tf, "taken"), run=fake_run([]), decide=None, probe=good_probe)
    bad = args(tmp, tf, "new"); bad[bad.index("--instance-id") + 1] = "missing"
    with pytest.raises(SystemExit):
        pl.main(bad, run=fake_run([]), decide=None, probe=good_probe)


def test_sandbox_must_be_docker(setup, monkeypatch):
    tmp, tf = setup
    calls = []
    monkeypatch.setenv("LOC_REPAIR_SANDBOX_MODE", "off")
    with pytest.raises(SystemExit):
        pl.main(args(tmp, tf), run=fake_run(calls), decide=None, probe=good_probe)
    monkeypatch.delenv("LOC_REPAIR_SANDBOX_MODE")
    with pytest.raises(SystemExit):
        pl.main(args(tmp, tf, "out2"), run=fake_run(calls), decide=None, probe=good_probe)
    assert calls == []


def test_extraction_failure_stops(setup):
    tmp, tf = setup
    calls = []
    assert pl.main(args(tmp, tf), run=fake_run(calls, extract_exit=1), decide=lambda *a: {"choice": "gemma-4"},
                   probe=good_probe) == 2
    s = json.load(open(tmp / "out" / "summary.json"))
    assert "extraction failed" in s["stopped"] and "repair" not in s


def test_report_for_another_task_stops(setup):
    tmp, tf = setup
    calls = []
    assert pl.main(args(tmp, tf), run=fake_run(calls, report_id="t2"), decide=lambda *a: {"choice": "gemma-4"},
                   probe=good_probe) == 2
    assert "another task" in json.load(open(tmp / "out" / "summary.json"))["stopped"]


def test_repair_watchdog_stop_is_recorded_and_nonzero(setup):
    tmp, tf = setup
    calls = []
    assert pl.main(args(tmp, tf), run=fake_run(calls, repair_exit=2), decide=lambda *a: {"choice": "qwen3.8"},
                   probe=good_probe) == 2
    s = json.load(open(tmp / "out" / "summary.json"))
    assert s["stopped"] == "repair run stopped by the watchdog" and s["repair"]["exit_code"] == 2
