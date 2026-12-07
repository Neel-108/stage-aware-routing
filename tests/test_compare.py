"""Tests for the policy comparison (synthetic outcomes only)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "benchmarks"))
from stage_routing import compare as C  # noqa: E402
from stage_routing import policies as P  # noqa: E402
import compare_policies  # noqa: E402

IDS = ["t1", "t2", "t3", "t4"]


def rec(solved, tokens, sec):
    return {"solved": solved, "tokens": tokens, "sec": sec}


def data():
    repairs = {
        P.QWEN: {"t1": rec(True, 1000, 100), "t2": rec(True, 2000, 200), "t3": rec(False, 3000, 300), "t4": rec(True, 500, 50)},
        P.GEMMA: {"t1": rec(True, 100, 10), "t2": rec(False, 200, 20), "t3": rec(False, 300, 30), "t4": rec(False, 50, 5)},
    }
    reports = {t: {"valid": True, "files_valid": ["a.py"], "input_tokens": 40, "output_tokens": 10, "elapsed_sec": 5}
               for t in IDS}
    reports["t2"]["files_valid"] = ["a.py", "b.py"]
    att = lambda: [{"input_tokens": 300, "output_tokens": 0, "latency_sec": 0.1}]
    laya_rep = {"t1": {"choice": "gemma-4", "attempts": att()}, "t2": {"choice": "qwen3.8", "attempts": att()},
                "t3": {"choice": "qwen3.8", "attempts": att()}, "t4": {"choice": "qwen3.8", "attempts": att()}}
    laya_issue = {t: {"choice": "qwen3.8", "attempts": att()} for t in IDS}
    return repairs, reports, laya_rep, laya_issue


def test_mcnemar_exact():
    a = {t: True for t in "abcde"}; b = {t: False for t in "abcde"}
    assert C.mcnemar(a, b) == (5, 0, 0.0625)
    assert C.mcnemar({"x": True, "y": False}, {"x": False, "y": True})[2] == 1.0
    assert C.mcnemar({"x": True}, {"x": True}) == (0, 0, 1.0)
    a = {i: i < 2 for i in range(10)}; b = {i: i >= 2 for i in range(10)}
    assert C.mcnemar(a, b)[2] == pytest.approx(0.109375)


def test_bootstrap_constant_and_missing():
    x = {"a": 10, "b": 10, "c": None}; y = {"a": 7, "b": 7, "c": 1}
    assert C.bootstrap_diff(x, y) == (6, 6, 6, 2)
    assert C.bootstrap_diff({"a": None}, {"a": 1}) == (None, None, None, 0)


def test_overhead_per_policy():
    ids, res = C.evaluate(IDS, *data())
    r = lambda name, t: res[name]["rows"][t]
    assert r("Always Qwen", "t1")["overhead_tokens"] == 0 and r("Always Qwen", "t1")["tokens"] == 1000
    assert r("One-file rule", "t1")["overhead_tokens"] == 50 and r("One-file rule", "t1")["model"] == P.GEMMA
    assert r("One-file rule", "t2")["model"] == P.QWEN
    assert r("Laya with report", "t1")["overhead_tokens"] == 350 and r("Laya with report", "t1")["tokens"] == 450
    assert r("Laya, issue only (ablation)", "t1")["overhead_tokens"] == 300
    assert P.gemma_count({t: res["Matched random"]["rows"][t]["model"] for t in ids}) == 1


def test_missing_usage_is_counted_not_zero():
    repairs, reports, laya_rep, laya_issue = data()
    laya_rep["t3"]["attempts"] = [{"input_tokens": None, "output_tokens": None, "latency_sec": 1.0}]
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    assert res["Laya with report"]["rows"]["t3"]["tokens"] is None
    line = [l for l in C.summarize(ids, res) if l["policy"] == "Laya with report"][0]
    assert line["tokens_missing"] == 1 and line["vs Always Qwen"]["tokens_paired_tasks"] == 3


def test_oracles_and_exclusion():
    ids, res = C.evaluate(IDS, *data(), excluded=["t4"])
    assert ids == ["t1", "t2", "t3"]
    tok = res["Token-oracle (bound)"]["rows"]
    assert tok["t1"]["model"] == P.GEMMA and tok["t2"]["model"] == P.QWEN and tok["t3"]["model"] == P.GEMMA
    line = [l for l in C.summarize(ids, res) if l["policy"] == "Always Gemma"][0]
    assert line["resolved"] == 1 and line["tasks"] == 3


def test_repair_record_rules():
    assert C.repair_record({"instance_id": "t", "status": "timeout"}, set(), set())["solved"] is False
    assert C.repair_record({"instance_id": "t", "status": "ok", "repair_usage": {"input_tokens": 5, "output_tokens": 1},
                            "elapsed_sec": 3}, {"t"}, set()) == {"solved": True, "tokens": 6, "sec": 3}
    with pytest.raises(ValueError):
        C.repair_record({"instance_id": "t", "status": "ok"}, set(), set())


def test_command_end_to_end(tmp_path):
    def w(name, rows):
        (tmp_path / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(tmp_path / name)
    (tmp_path / "tasks.json").write_text(json.dumps({"tasks": [{"instance_id": t} for t in IDS]}))
    run = lambda: [{"instance_id": t, "status": "ok", "elapsed_sec": 10, "repair_usage": {"input_tokens": 100, "output_tokens": 5}} for t in IDS]
    (tmp_path / "qs.json").write_text(json.dumps({"resolved_ids": IDS, "unresolved_ids": []}))
    (tmp_path / "gs.json").write_text(json.dumps({"resolved_ids": ["t1"], "unresolved_ids": ["t2", "t3", "t4"]}))
    _, reports, laya_rep, laya_issue = data()
    argv = ["--tasks", str(tmp_path / "tasks.json"), "--qwen-run", w("q.jsonl", run()), "--qwen-scores", str(tmp_path / "qs.json"),
            "--gemma-run", w("g.jsonl", run()), "--gemma-scores", str(tmp_path / "gs.json"),
            "--reports", w("r.jsonl", [dict(v, instance_id=k) for k, v in reports.items()]),
            "--laya-report", w("lr.jsonl", [dict(v, instance_id=k) for k, v in laya_rep.items()]),
            "--laya-issue", w("li.jsonl", [dict(v, instance_id=k) for k, v in laya_issue.items()]),
            "--out-md", str(tmp_path / "res.md"), "--out-json", str(tmp_path / "res.json")]
    compare_policies.main(argv)
    md = (tmp_path / "res.md").read_text()
    assert "| Always Qwen | 4/4 |" in md and "| Always Gemma | 1/4 |" in md
    assert json.load(open(tmp_path / "res.json"))["tasks"] == IDS
    with pytest.raises(SystemExit):
        compare_policies.main(argv)


def cli_files(tmp_path, q_scores, g_scores, q_status=None, exclude=None):
    """Write a full set of synthetic input files and return the command arguments."""
    def w(name, rows):
        (tmp_path / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(tmp_path / name)
    (tmp_path / "tasks.json").write_text(json.dumps({"tasks": [{"instance_id": t} for t in IDS]}))
    run = lambda st: [{"instance_id": t, "status": (st or {}).get(t, "ok"), "elapsed_sec": 10,
                       "repair_usage": {"input_tokens": 100, "output_tokens": 5}} for t in IDS]
    (tmp_path / "qs.json").write_text(json.dumps(q_scores))
    (tmp_path / "gs.json").write_text(json.dumps(g_scores))
    _, reports, laya_rep, laya_issue = data()
    argv = ["--tasks", str(tmp_path / "tasks.json"), "--qwen-run", w("q.jsonl", run(q_status)),
            "--qwen-scores", str(tmp_path / "qs.json"), "--gemma-run", w("g.jsonl", run(None)),
            "--gemma-scores", str(tmp_path / "gs.json"),
            "--reports", w("r.jsonl", [dict(v, instance_id=k) for k, v in reports.items()]),
            "--laya-report", w("lr.jsonl", [dict(v, instance_id=k) for k, v in laya_rep.items()]),
            "--laya-issue", w("li.jsonl", [dict(v, instance_id=k) for k, v in laya_issue.items()]),
            "--out-md", str(tmp_path / "res.md"), "--out-json", str(tmp_path / "res.json")]
    if exclude:
        (tmp_path / "ex.txt").write_text("\n".join(exclude) + "\n")
        argv += ["--exclude", str(tmp_path / "ex.txt")]
    return argv


def test_excluded_task_without_score_is_fine(tmp_path):
    argv = cli_files(tmp_path, {"resolved_ids": ["t1", "t2", "t3"], "unresolved_ids": []},
                     {"resolved_ids": [], "unresolved_ids": ["t1", "t2", "t3"]}, exclude=["t4"])
    compare_policies.main(argv)
    assert json.load(open(tmp_path / "res.json"))["tasks"] == ["t1", "t2", "t3"]


def test_score_integrity_checks(tmp_path):
    cases = [({"resolved_ids": ["t1"], "unresolved_ids": ["t1", "t2", "t3", "t4"]}, None),
             ({"resolved_ids": IDS + ["other"], "unresolved_ids": []}, None),
             ({"resolved_ids": IDS, "unresolved_ids": []}, {"t2": "agent_failed"})]
    for i, (qs, status) in enumerate(cases):
        d = tmp_path / str(i); d.mkdir()
        argv = cli_files(d, qs, {"resolved_ids": [], "unresolved_ids": IDS}, q_status=status)
        with pytest.raises(SystemExit):
            compare_policies.main(argv)


def test_laya_skipped_on_invalid_report_costs_zero():
    repairs, reports, laya_rep, laya_issue = data()
    reports["t3"] = {"valid": False, "reason": "repository changed", "input_tokens": 40, "output_tokens": 10, "elapsed_sec": 5}
    del laya_rep["t3"]
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    row = res["Laya with report"]["rows"]["t3"]
    assert row["model"] == P.QWEN and row["overhead_tokens"] == 50 and row["tokens"] == 3050
    assert res["Laya with report"]["fallbacks"]["t3"] == "Laya skipped, invalid report: repository changed"
    del laya_issue["t3"]
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    assert res["Laya, issue only (ablation)"]["rows"]["t3"]["overhead_tokens"] is None


def test_random_assignments_do_not_change_with_exclusions():
    _, full = C.evaluate(IDS, *data())
    _, part = C.evaluate(IDS, *data(), excluded=["t2"])
    for name in ("Random (p = 0.5)", "Matched random"):
        for t in ("t1", "t3", "t4"):
            assert full[name]["rows"][t]["model"] == part[name]["rows"][t]["model"]


def test_separate_paired_counts_and_unavailable_totals():
    repairs, reports, laya_rep, laya_issue = data()
    repairs[P.QWEN]["t2"] = rec(True, 2000, None)
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    line = [l for l in C.summarize(ids, res) if l["policy"] == "Always Gemma"][0]
    s = line["vs Always Qwen"]
    assert s["tokens_paired_tasks"] == 4 and s["time_paired_tasks"] == 3
    assert line["overhead_hours"] == 0
    for t in IDS:
        laya_issue[t]["attempts"] = [{"input_tokens": None, "output_tokens": None, "latency_sec": None}]
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    lines = C.summarize(ids, res)
    abl = [l for l in lines if l["policy"].startswith("Laya, issue")][0]
    assert abl["tokens_M"] is None and abl["overhead_hours"] is None
    assert "| Laya, issue only (ablation) | " in C.markdown(lines, []) and "n/a" in C.markdown(lines, [])


def test_oracle_marks_uncertain_bound():
    repairs, reports, laya_rep, laya_issue = data()
    repairs[P.GEMMA]["t1"] = rec(True, None, 10)
    ids, res = C.evaluate(IDS, repairs, reports, laya_rep, laya_issue)
    assert res["Token-oracle (bound)"]["rows"]["t1"]["bound_uncertain"] is True
    assert res["Time-oracle (bound)"]["rows"]["t1"]["bound_uncertain"] is False
    line = [l for l in C.summarize(ids, res) if l["policy"] == "Token-oracle (bound)"][0]
    assert line["bound_uncertain"] == 1


def test_empty_patch_counts_as_unresolved():
    row = {"instance_id": "a__a-1", "status": "ok", "predicted_diff": "",
           "repair_usage": {"input_tokens": 10, "output_tokens": 5}, "elapsed_sec": 3.0}
    assert C.repair_record(row, set(), set()) == {"solved": False, "tokens": 15, "sec": 3.0}


def test_patch_without_score_still_stops():
    row = {"instance_id": "a__a-1", "status": "ok", "predicted_diff": "diff --git a/x b/x\n",
           "repair_usage": {}, "elapsed_sec": 1.0}
    with pytest.raises(ValueError, match="has no score"):
        C.repair_record(row, set(), set())


def test_empty_patch_scored_resolved_stops():
    row = {"instance_id": "a__a-1", "status": "ok", "predicted_diff": "  ",
           "repair_usage": {}, "elapsed_sec": 1.0}
    with pytest.raises(ValueError, match="empty patch but is scored as resolved"):
        C.repair_record(row, {"a__a-1"}, set())
