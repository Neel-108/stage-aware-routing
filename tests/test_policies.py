"""Tests for the routing policies (synthetic data, no model calls)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from stage_routing import policies as p  # noqa: E402

IDS = [f"t{i}" for i in range(20)]


def test_always():
    assert set(p.always(IDS, p.GEMMA).values()) == {p.GEMMA}
    assert list(p.always(IDS, p.QWEN)) == IDS
    with pytest.raises(ValueError):
        p.always(IDS, "llama")


def test_random_half_is_reproducible_and_covers_all():
    a, b = p.random_half(IDS), p.random_half(IDS)
    assert a == b and list(a) == IDS and set(a.values()) <= {p.GEMMA, p.QWEN}
    assert p.random_half(IDS, seed=1) != a


def test_matched_random_exact_count():
    for k in (0, 7, 20):
        a = p.matched_random(IDS, k)
        assert p.gemma_count(a) == k and list(a) == IDS
    assert p.matched_random(IDS, 7) == p.matched_random(IDS, 7)
    with pytest.raises(ValueError):
        p.matched_random(IDS, 21)


def test_one_file_rule_and_report_fallbacks():
    reports = {
        "t0": {"valid": True, "files_valid": ["a.py"]},
        "t1": {"valid": True, "files_valid": ["a.py", "b.py"]},
        "t2": {"valid": False, "reason": "repository changed", "files_valid": ["a.py"]},
        "t3": {"valid": True, "files_valid": ["a.py", "a.py"]},
    }
    a = p.one_file_rule(IDS, reports)
    assert a["t0"] == p.GEMMA and a["t1"] == p.QWEN and a["t2"] == p.QWEN and a["t3"] == p.GEMMA
    assert a["t9"] == p.QWEN and list(a) == IDS
    fb = p.report_fallbacks(IDS, reports)
    assert fb["t2"] == "invalid report: repository changed" and fb["t9"] == "no exploration report"
    assert "t0" not in fb and len(fb) == 17


def test_laya_choice_and_visible_fallbacks():
    decisions = {"t0": {"choice": "gemma-4", "fallback": False}, "t1": {"choice": "qwen3.8", "fallback": False},
                 "t2": {"choice": "odd", "fallback": False},
                 "t3": {"choice": "qwen3.8", "fallback": True, "failure": "still truncated after shortening"}}
    a = p.laya(IDS, decisions)
    assert a["t0"] == p.GEMMA and a["t1"] == p.QWEN and a["t2"] == p.QWEN and a["t3"] == p.QWEN and a["t5"] == p.QWEN
    fb = p.laya_fallbacks(IDS, decisions)
    assert fb["t2"] == "unexpected choice 'odd'"
    assert fb["t3"] == "Laya failed: still truncated after shortening" and fb["t5"] == "no Laya decision"
    assert "t0" not in fb and "t1" not in fb and len(fb) == 18


def test_duplicate_ids_rejected_everywhere():
    dup = ["t0", "t1", "t0"]
    for call in (lambda: p.always(dup, p.QWEN), lambda: p.random_half(dup), lambda: p.matched_random(dup, 1),
                 lambda: p.one_file_rule(dup, {}), lambda: p.laya(dup, {}),
                 lambda: p.report_fallbacks(dup, {}), lambda: p.laya_fallbacks(dup, {})):
        with pytest.raises(ValueError):
            call()
