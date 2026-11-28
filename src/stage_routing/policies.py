"""Routing policies compared in the main experiment (D13).

Each policy returns {instance_id: model} for every task, in the order of the task list.
Models are named as in the Laya criteria: "gemma-4" or "qwen3.8".
No policy looks at repair outcomes. Fallbacks to Qwen are listed separately with their reason,
so they stay visible in the evaluation.
"""
import random

# Model names as used in the Laya criteria.
GEMMA, QWEN = "gemma-4", "qwen3.8"
# Seed for both random policies (D13).
SEED = 2028


def check_ids(task_ids):
    """Return the task IDs as a list. Duplicate IDs raise an error."""
    ids = list(task_ids)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate task IDs")
    return ids


def always(task_ids, model):
    """Send every task to the same model."""
    if model not in (GEMMA, QWEN):
        raise ValueError(f"unknown model {model!r}")
    return {t: model for t in check_ids(task_ids)}


def random_half(task_ids, seed=SEED):
    """Each task to Gemma with probability 0.5, drawn in task-list order."""
    rng = random.Random(seed)
    return {t: GEMMA if rng.random() < 0.5 else QWEN for t in check_ids(task_ids)}


def matched_random(task_ids, n_gemma, seed=SEED):
    """Exactly n_gemma tasks to Gemma, chosen at random. n_gemma comes from Laya's decisions."""
    ids = check_ids(task_ids)
    if not 0 <= n_gemma <= len(ids):
        raise ValueError(f"n_gemma {n_gemma} out of range")
    # sample() picks n_gemma different tasks. The same seed always picks the same tasks.
    picked = set(random.Random(seed).sample(ids, n_gemma))
    return {t: GEMMA if t in picked else QWEN for t in ids}


def report_fallbacks(task_ids, reports):
    """Tasks without a valid exploration report, with the reason. These go to Qwen."""
    out = {}
    for t in check_ids(task_ids):
        r = reports.get(t)
        if not r:
            out[t] = "no exploration report"
        elif r.get("valid") is not True:
            out[t] = f"invalid report: {r.get('reason')}"
    return out


def one_file_rule(task_ids, reports):
    """Gemma if the valid report names exactly one existing file, otherwise Qwen.
    A missing or invalid report falls back to Qwen (see report_fallbacks)."""
    ids = check_ids(task_ids)
    bad = report_fallbacks(ids, reports)
    return {t: GEMMA if t not in bad and len(set(reports[t].get("files_valid") or [])) == 1 else QWEN for t in ids}


def laya_fallbacks(task_ids, decisions):
    """Tasks where Laya gave no usable choice, with the reason. These go to Qwen."""
    out = {}
    for t in check_ids(task_ids):
        d = decisions.get(t)
        if not d:
            out[t] = "no Laya decision"
        elif d.get("fallback") is True:
            out[t] = f"Laya failed: {d.get('failure')}"
        elif d.get("choice") not in (GEMMA, QWEN):
            out[t] = f"unexpected choice {d.get('choice')!r}"
    return out


def laya(task_ids, decisions):
    """Laya's choice per task; Qwen where laya_fallbacks lists the task."""
    ids = check_ids(task_ids)
    bad = laya_fallbacks(ids, decisions)
    return {t: QWEN if t in bad else decisions[t]["choice"] for t in ids}


def gemma_count(assignment):
    """Number of tasks sent to Gemma."""
    return sum(1 for m in assignment.values() if m == GEMMA)
