"""Ask Laya which model should repair a bug (D13).

The question and criteria are fixed by D13 and must not be changed.
Every attempt is recorded, including failed and truncated ones.
Missing usage values stay None, never 0. A reply without usage information
is not accepted, because truncation cannot be ruled out.
"""
import http.client
import json
import math
import re
import time
import urllib.error
import urllib.request

# Question and criteria sent to Laya. Fixed by D13, do not edit.
INSTRUCTIONS = "Which model should repair this bug?"
CRITERIA = {
    "gemma-4": "The bug is localized to one or two files, the cause is clear, estimated difficulty is easy, and few uncertainties remain.",
    "qwen3.8": "The bug spans several files or components, the cause is unclear, estimated difficulty is medium or hard, or important uncertainties remain.",
}
# Model used when Laya gives no usable answer.
FALLBACK = "qwen3.8"
# Failed calls allowed in total before falling back.
MAX_ERROR_TRIES = 3
# Report headings, kept when a report has to be shortened.
HEADINGS = ["Bug", "Relevant files", "Possible cause", "Estimated difficulty", "Uncertainties"]
# Usage values copied from every reply into the attempt record.
USAGE_FIELDS = ("input_tokens", "output_tokens", "state_tokens", "state_tokens_dropped", "truncated", "truncated_questions")


def build_body(text):
    """Request body in the format of Laya's API."""
    return {"state": {"request": text},
            "questions": {"model": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": CRITERIA}}}


def http_post(url, key, body, timeout):
    """Send one request to Laya and return the parsed JSON reply."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def number(x):
    """True for a real, finite number. True and False do not count."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def read_reply(reply):
    """Return (fields, problem). fields holds what could be read; problem is None for a usable reply."""
    # Start with every field missing, then fill in what the reply has.
    f = {k: None for k in USAGE_FIELDS + ("choice", "probabilities", "confidence", "answer_confidence")}
    if not isinstance(reply, dict):
        return f, "malformed reply (not an object)"
    usage, answers = reply.get("usage"), reply.get("answers")
    if isinstance(usage, dict):
        for k in USAGE_FIELDS:
            f[k] = usage.get(k)
    ans = answers.get("model") if isinstance(answers, dict) else None
    if not isinstance(ans, dict):
        return f, "malformed reply (no model answer)"
    for k in ("choice", "probabilities", "confidence", "answer_confidence"):
        f[k] = ans.get(k)
    # Without usage data there is no way to know if the text was cut, so the reply is not used.
    if not isinstance(usage, dict) or not isinstance(f["truncated"], bool):
        return f, "usage missing (truncation unknown)"
    dropped, tq = f["state_tokens_dropped"], f["truncated_questions"]
    if not (number(dropped) and dropped >= 0) or not (isinstance(tq, list) and all(isinstance(q, str) for q in tq)):
        return f, "truncation info malformed"
    if ans.get("type") != "choice":
        return f, "answer is not a choice"
    if not isinstance(f["choice"], str) or f["choice"] not in CRITERIA:
        return f, f"unexpected choice {f['choice']!r}"
    # Probabilities must be real numbers between 0 and 1 that add up to 1.
    p = f["probabilities"]
    if not isinstance(p, dict) or set(p) != set(CRITERIA):
        return f, "probabilities missing or for unexpected options"
    if not all(number(v) and 0 <= v <= 1 for v in p.values()) or abs(sum(p.values()) - 1) > 0.01:
        return f, "probabilities not valid numbers between 0 and 1 summing to 1"
    return f, None


def is_truncated(f):
    """True if Laya reports that any part of the request was cut."""
    dropped = f["state_tokens_dropped"]
    tq = f["truncated_questions"]
    return (f["truncated"] is True or (number(dropped) and dropped > 0)
            or (isinstance(tq, list) and "model" in tq))


def shorten(text, keep_fraction):
    """Shorten from the end. Report headings are kept; each section is cut to the same fraction."""
    pattern = re.compile(r"^\s*(" + "|".join(re.escape(h) for h in HEADINGS) + r")\s*:", re.MULTILINE)
    found = list(pattern.finditer(text))
    if [m.group(1) for m in found] != HEADINGS:
        words = text.split()
        return " ".join(words[:max(1, int(len(words) * keep_fraction))])
    parts = []
    for i, m in enumerate(found):
        stop = found[i + 1].start() if i + 1 < len(found) else len(text)
        words = text[m.end():stop].split()
        parts.append(f"{m.group(1)}: " + " ".join(words[:max(1, int(len(words) * keep_fraction))]))
    return "\n".join(parts)


def decide(text, url, key, timeout=30, post=http_post):
    """One routing decision. Returns a JSON-ready record with every attempt."""
    attempts, errors, shortened = [], 0, False
    current = text
    # Loop until there is a usable answer or a reason to stop:
    # - a call error or a bad reply is retried, up to MAX_ERROR_TRIES in total;
    # - a truncated answer is not used; the text is shortened once and sent again;
    # - still truncated after shortening, or too many errors: fall back to Qwen.
    while True:
        rec = {"attempt": len(attempts) + 1, "shortened": shortened, "request_words": len(current.split()),
               "latency_sec": None, "error": None}
        start = time.time()
        try:
            reply = post(url, key, build_body(current), timeout)
            fields, problem = read_reply(reply)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as ex:
            fields, problem = read_reply(None)[0], type(ex).__name__
        rec["latency_sec"] = round(time.time() - start, 3)
        rec.update(fields)
        rec["error"] = problem
        attempts.append(rec)

        if problem is None and is_truncated(fields):
            rec["error"] = "truncated"
            if shortened:
                return result(attempts, None, "still truncated after shortening")
            total, dropped = fields["state_tokens"], fields["state_tokens_dropped"]
            # Keep the share of the text Laya could read, times 0.9 as a safety margin.
            # If Laya does not say how much was dropped, keep 70 percent.
            keep = (total - dropped) / total * 0.9 if number(total) and number(dropped) and total > 0 and dropped > 0 else 0.7
            current, shortened = shorten(current, keep), True
            continue
        if problem is None:
            return result(attempts, rec["choice"], None)
        errors += 1
        if errors >= MAX_ERROR_TRIES:
            return result(attempts, None, f"{errors} failed attempts, last: {problem}")


def result(attempts, choice, failure):
    """Final record for one decision: Laya's choice, or Qwen on fallback, plus all attempts."""
    lat = [a["latency_sec"] for a in attempts if a["latency_sec"] is not None]
    return {"choice": choice if choice else FALLBACK, "laya_choice": choice, "fallback": choice is None,
            "failure": failure, "attempts": attempts, "n_attempts": len(attempts),
            "total_latency_sec": round(sum(lat), 3) if lat else None}
