import pytest

from stage_routing import supplementary as S


def rows(solved, tokens, sec=1.0):
    return {t: {"solved": solved, "tokens": tokens, "sec": sec} for t in ("a", "b", "c", "d")}


def test_simulate_keeps_exact_gemma_count():
    res, tok, sec = S.simulate(rows(True, 10), rows(False, 1), ["a", "b", "c", "d"], 2, n=50)
    assert set(res) == {2} and set(tok) == {22}


def test_simulate_stops_on_missing_tokens():
    q = rows(True, 10)
    q["a"]["tokens"] = None
    with pytest.raises(ValueError, match="missing tokens"):
        S.simulate(q, rows(False, 1), ["a", "b", "c", "d"], 2, n=5)


def test_share_direction():
    assert S.share([1, 2, 3, 4], 2, "higher") == (3 + 1) / 5
    assert S.share([1, 2, 3, 4], 2, "lower") == (2 + 1) / 5


def test_joint_share():
    # Laya: 3 solved, 6 tokens. Only the draw (3, 5) qualifies: (3, 7) uses more tokens,
    # (2, 1) solves fewer, (4, 6) uses the same tokens, which is not fewer.
    assert S.joint_share([3, 3, 2, 4], [5, 7, 1, 6], 3, 6) == (1 + 1) / 5
