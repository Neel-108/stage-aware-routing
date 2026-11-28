"""Tests for the Laya client with a fake Laya (no network calls)."""
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from stage_routing import laya_client as lc  # noqa: E402

REPORT = ("Bug: crash on non-ASCII host names in mail headers\n"
          "Relevant files: django/core/mail/message.py\n"
          "Possible cause: header encoding uses the message charset\n"
          "Estimated difficulty: easy\n"
          "Uncertainties: exact DNS_NAME value not checked")


def reply(choice="gemma-4", truncated=False, dropped=0, probs=None, typ="choice"):
    return {"answers": {"model": {"type": typ, "choice": choice, "confidence": 0.2, "answer_confidence": 0.6,
                                  "probabilities": probs if probs is not None else {"gemma-4": 0.6, "qwen3.8": 0.4}}},
            "usage": {"input_tokens": 120, "output_tokens": 0, "state_tokens": 80, "state_tokens_dropped": dropped,
                      "truncated": truncated, "truncated_questions": []}}


def fake(*replies):
    calls = []
    def post(url, key, body, timeout):
        calls.append(body)
        r = replies[len(calls) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    return post, calls


def test_valid_choice_and_recorded_fields():
    post, calls = fake(reply("gemma-4"))
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["choice"] == "gemma-4" and r["fallback"] is False and r["n_attempts"] == 1
    a = r["attempts"][0]
    assert a["input_tokens"] == 120 and a["output_tokens"] == 0 and a["truncated_questions"] == []
    assert a["confidence"] == 0.2 and a["answer_confidence"] == 0.6
    q = calls[0]["questions"]["model"]
    assert q["instructions"] == lc.INSTRUCTIONS and q["criteria"] == lc.CRITERIA
    assert calls[0]["state"]["request"] == REPORT


def test_unexpected_choice_falls_back_after_three_tries():
    post, calls = fake(reply("llama"), reply("llama"), reply("llama"))
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["choice"] == "qwen3.8" and r["fallback"] is True and r["n_attempts"] == 3
    assert "unexpected choice" in r["failure"]


def test_network_error_then_success():
    post, calls = fake(urllib.error.URLError("down"), reply("qwen3.8"))
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["choice"] == "qwen3.8" and r["fallback"] is False and r["n_attempts"] == 2
    assert r["attempts"][0]["error"] == "URLError"


def test_truncated_is_shortened_once_with_headings_kept():
    post, calls = fake(reply(truncated=True, dropped=40), reply("gemma-4"))
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["choice"] == "gemma-4" and r["n_attempts"] == 2 and r["attempts"][1]["shortened"] is True
    sent = calls[1]["state"]["request"]
    assert all(f"{h}:" in sent for h in lc.HEADINGS)
    assert len(sent.split()) < len(REPORT.split())


def test_still_truncated_falls_back():
    post, calls = fake(reply(truncated=True, dropped=10), reply(truncated=True, dropped=5))
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["choice"] == "qwen3.8" and r["fallback"] is True and r["n_attempts"] == 2
    assert r["failure"] == "still truncated after shortening"


def test_missing_usage_is_not_accepted():
    rep = reply("gemma-4"); rep.pop("usage")
    post, calls = fake(rep, rep, rep)
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["fallback"] is True and r["n_attempts"] == 3 and "truncation unknown" in r["failure"]
    assert r["attempts"][0]["input_tokens"] is None


def test_truncated_flag_not_boolean_is_not_accepted():
    rep = reply("gemma-4"); rep["usage"]["truncated"] = "no"
    post, calls = fake(rep, rep, rep)
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["fallback"] is True and "truncation unknown" in r["failure"]


def test_bad_probabilities_are_not_accepted():
    for probs in ({"gemma-4": "0.6", "qwen3.8": 0.4}, {"gemma-4": float("nan"), "qwen3.8": 0.4},
                  {"gemma-4": 1.2, "qwen3.8": -0.2}, {"gemma-4": 0.9, "qwen3.8": 0.6}):
        bad = reply("gemma-4", probs=probs)
        post, calls = fake(bad, bad, bad)
        r = lc.decide(REPORT, "u", "k", post=post)
        assert r["fallback"] is True and "probabilities" in r["failure"], probs


def test_malformed_replies_do_not_crash():
    post, calls = fake("not json object", {"answers": ["x"]}, {"answers": {"model": "x"}, "usage": 5})
    r = lc.decide(REPORT, "u", "k", post=post)
    assert r["fallback"] is True and r["n_attempts"] == 3 and "malformed" in r["failure"]


def test_plain_text_is_cut_from_the_end():
    assert lc.shorten("one two three four five six seven eight nine ten", 0.5) == "one two three four five"


def test_choice_not_a_string_does_not_crash():
    for bad_choice in (["gemma-4"], {"gemma-4": 1}, 7):
        bad = reply(bad_choice)
        post, calls = fake(bad, bad, bad)
        r = lc.decide(REPORT, "u", "k", post=post)
        assert r["fallback"] is True and "unexpected choice" in r["failure"], bad_choice


def test_malformed_truncation_info_is_an_error():
    for field, value in (("state_tokens_dropped", "0"), ("state_tokens_dropped", None), ("state_tokens_dropped", -1),
                         ("truncated_questions", "model"), ("truncated_questions", None), ("truncated_questions", [1])):
        bad = reply("gemma-4"); bad["usage"][field] = value
        post, calls = fake(bad, bad, bad)
        r = lc.decide(REPORT, "u", "k", post=post)
        assert r["fallback"] is True and "truncation info malformed" in r["failure"], (field, value)
